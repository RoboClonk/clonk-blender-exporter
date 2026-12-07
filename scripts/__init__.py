#----------------------------------------------------------
# File panel_props.py
#----------------------------------------------------------
import bpy
import mathutils
import math
import json
import os
from pathlib import Path
from .export import report
from .export.report import *
from .export import mesh
from .export import skeleton
from .export import material
from .export import util
from .export import config
import importlib
importlib.reload(report)
importlib.reload(mesh)
importlib.reload(skeleton)
importlib.reload(material)
importlib.reload(util)
importlib.reload(config)


clonkArmature = None
clonkArmatureHelper = None

bl_info = {
	"name": "OpenClonk Exporter",
	"description": "Export mesh and skeleton files for OpenClonk (which mainly uses the Ogre format)",
	"author": "Richard Gerum",
	"version": (1, 0, "rc3"),
	"blender": (3, 0, 0),
	"location": "View3D > Misc > Clonk Export",
	"warning": "", # used for warning icon and text in addons panel
	"wiki_url": "https://github.com/rgerum/clonk-blender-exporter",
	"tracker_url": "https://github.com/rgerum/clonk-blender-exporter/issues",
	"support": "COMMUNITY",
	"category": "Import-Export",
}

def Trans_Identity():
	return mathutils.Matrix()
	
def Trans_Translate(x, y, z):
	return mathutils.Matrix.Translation((x, y, z))
	
def Trans_Rotate(angle, x, y, z):
	return mathutils.Matrix.Rotation(angle*math.pi/180, 4, (x, y, z))
	
def Trans_Scale(x, y=None, z=None):
	if y is None:
		y = x
	if z is None:
		z = x
	return mathutils.Matrix.Scale(x, 4, (1, 0, 0))*mathutils.Matrix.Scale(y, 4, (0, 1, 0))*mathutils.Matrix.Scale(z, 4, (0, 0, 1))

def Trans_Mul(a, b):
	return a*b

def applyTransformation(ob, trans):
	if trans is None:
		trans = Trans_Identity()
	else:
		trans = eval(trans)
		trans = trans*mathutils.Matrix(((1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))
	
	ob.location = trans.to_translation()
	ob.rotation_quaternion = trans.to_quaternion()
	ob.rotation_mode = "QUATERNION"
	ob.scale = trans.to_scale()
	
 
 
# material properties
def MaterialChanged(mat, context):
	for i in range(4):
		mat.diffuse_color[i] = mat.clonkDiffuse[i]
	if mat.clonkTexture is None:
		mat.use_nodes = False
	else:
		mat.use_nodes = True
		for node in mat.node_tree.nodes:
			image = getattr(node, "image", None)
			if image is not None:
				node.image = mat.clonkTexture
				break
		else:
			if len(mat.node_tree.nodes):
				output_node = mat.node_tree.nodes[0]
			else:
				output_node = mat.node_tree.nodes.new(type='ShaderNodeOutputMaterial')
			if len(mat.node_tree.nodes) > 1:
				diffuse_node = mat.node_tree.nodes[1]
			else:  
				diffuse_node = mat.node_tree.nodes.new(type="ShaderNodeBsdfDiffuse")
			if len(mat.node_tree.nodes) > 2:
				image_node = mat.node_tree.nodes[2]
			else:  
				image_node = mat.node_tree.nodes.new(type="ShaderNodeTexImage")
			mat.node_tree.links.new(diffuse_node.outputs[0], output_node.inputs[0])
			mat.node_tree.links.new(image_node.outputs[0], diffuse_node.inputs[0])
			image_node.image = mat.clonkTexture
			print("new nodes needed")
	for area in bpy.context.screen.areas:
		if area.type == 'IMAGE_EDITOR' :
			area.spaces.active.image = mat.clonkTexture
	print(mat, context)
	

	
class ClonkImageLoadOperator(bpy.types.Operator):

	"""Create render for all chracters"""
	bl_idname = "clonk.add_image_texture"
	bl_label = "Open Image"
	bl_options = {'REGISTER'}

	# Define this to tell 'fileselect_add' that we want a directory
	filepath: bpy.props.StringProperty()

	def execute(self, context):
		mat = context.object.active_material
		mat.clonkTexture = bpy.data.images.load(self.filepath)
		print("Selected dir: '" + self.filepath + "'")

		return {'FINISHED'}

	def invoke(self, context, event):
		# Open browser, take reference to 'self' read the path to selected
		# file, put path in predetermined self fields.
		# See: https://docs.blender.org/api/current/bpy.types.WindowManager.html#bpy.types.WindowManager.fileselect_add
		context.window_manager.fileselect_add(self)
		# Tells Blender to hang on for the slow user input
		return {'RUNNING_MODAL'}
	
class CLONK_PANEL_PT_material(bpy.types.Panel):
	bl_space_type = 'PROPERTIES'
	bl_region_type = 'WINDOW'
	bl_context = "material"
	bl_label = "Clonk Material"
	 
	def draw(self, context):
		mat = context.material
		self.layout.prop(mat, 'clonkReceiveShadows')
		self.layout.prop(mat, 'clonkAmbient')
		self.layout.prop(mat, 'clonkDiffuse')        
		self.layout.prop(mat, 'clonkSpecular')        
		self.layout.prop(mat, 'clonkSpecularSize')        
		self.layout.prop(mat, 'clonkEmissive')        
		row = self.layout.row()
		row.prop(mat, 'clonkTexture')
		row.operator("clonk.add_image_texture", icon="FILE_FOLDER", text="")
 
 
#   Button
class OBJECT_OT_Button(bpy.types.Operator):
	bl_idname = "clonk.export_mesh"
	bl_label = "Export Mesh"
 
	def execute(self, context):
		ob = context.object
		if ob.type == "ARMATURE":
			if len(ob.children):
			   ob = ob.children[0]
			   
		target_folder = Path(bpy.data.filepath).parent / "export"
		materials = mesh.dot_mesh(ob, target_folder, overwrite=True)

		material.writeMaterials(target_folder / "Scene.material", materials)
		Report.show()
		return{'FINISHED'}

def reset_transform(ob, reset_scale=False):
	if ob:
		if ob.rotation_mode == "QUATERNION":
			ob.rotation_quaternion = [0,0,0,1.0]
		else:
			ob.rotation_euler = [0,0,0]

		ob.location = [0,0,0]

		if reset_scale:
			ob.scale = [1.0, 1.0, 1.0]

class OBJECT_OT_Button2(bpy.types.Operator):
	bl_idname = "clonk.export_skeleton_all"
	bl_label = "Export Skeleton"
 
	def execute(self, context):
		global clonkArmature
		global clonkArmatureHelper

		if len(bpy.data.armatures) == 0:
			print("No skeletons to export")
			return

		if clonkArmature == None:
			# get the Armatures
			if bpy.data.objects.get("Armature") != None:
				clonkArmature = bpy.data.objects["Armature"]
			else:
				clonkArmature = None
				print("Clonk Armature could not be found uses selected armature.")

		if clonkArmatureHelper == None:
			if bpy.data.objects.get("CONTROL_body") != None:
				clonkArmatureHelper = bpy.data.objects["CONTROL_body"]
			else:
				clonkArmatureHelper = None
				print("No CONTROL_body found, continue without.")

		ob = context.object
		
		#
		xml_export_path = os.path.dirname(bpy.data.filepath)+"/export"
		skeleton_export_path = os.path.dirname(bpy.data.filepath)+"/export"

		skeleton.dot_skeleton(ob, xml_export_path, skeleton_export_path, overwrite=True)
		Report.show()
		
		if bpy.data.objects.get("Armature") != None:
			clonkArmature = bpy.data.objects["Armature"]
			reset_transform(clonkArmature)

		if bpy.data.objects.get("CONTROL_body") != None:
			clonkArmatureHelper = bpy.data.objects["CONTROL_body"]
			reset_transform(clonkArmatureHelper)

		return{'FINISHED'}
 
#    Property panel
class CLONK_PT_action_export(bpy.types.Panel):
	bl_label = "Action Export"
	bl_space_type = "VIEW_3D"
	bl_region_type = "UI"
	
	@classmethod
	def poll(cls, context):
		ob = bpy.context.object
		if not ob:
			return

		try:
			action = ob.animation_data.action
		except AttributeError:
			action = None
		if action is not None:
			return True
 
	def draw(self, context):
		ob = bpy.context.object
		if not ob:
			return
		layout = self.layout

		try:
			action = ob.animation_data.action
		except AttributeError:
			action = None
		if action is not None:
			self.layout.label(text="Name: "+ob.animation_data.action.name)
			layout.prop(ob.animation_data.action, 'clonkActionDoExport')
			layout.prop(ob.animation_data.action, 'clonkActionExportName')
			layout.prop(ob.animation_data.action, 'use_frame_range')
			range_layout = layout.row(align=True)
			range_layout.active = ob.animation_data.action.use_frame_range
			range_layout.prop(ob.animation_data.action, 'frame_start')
			range_layout.prop(ob.animation_data.action, 'frame_end')

class Clonk_Render_PT(bpy.types.Panel):
	bl_label = "Clonk Render"
	bl_space_type = "VIEW_3D"
	bl_region_type = "UI"
 
	def draw(self, context):
		layout = self.layout

		#bpy.ops.render.render()
		layout.operator("clonk.normalrender", icon="RENDER_STILL")
		#layout.prop(ob.animation_data.action, 'frame_end')

class NormalRender_OT_Button(bpy.types.Operator):
	bl_idname = "clonk.normalrender"
	bl_label = "Render Graphics and Normal"
 
	def execute(self, context):
		scene = context.scene

		default_outputpath = scene.render.filepath
		if bpy.data.is_saved:
			path = Path(bpy.data.filepath)
			path = path.parent
			scene.render.filepath = os.path.join(str(path), "Graphics.8.png")
		else:
			scene.render.filepath = os.path.join(default_outputpath, "Graphics.8.png")


		bpy.ops.render.render(write_still=True)


		script_file = os.path.realpath(__file__)
		AddonDir = os.path.dirname(script_file)
		dir = Path(AddonDir)
		if bpy.data.materials.find("NormalFromCamera") == -1:
			bpy.ops.wm.append(
				filepath="WorldAndNormalMaterial.blend",
				directory=str(Path.joinpath(dir, "WorldAndNormalMaterial.blend", "Material")),
				filename="NormalFromCamera"
			)

		if bpy.data.worlds.find("NormalColorWorld") == -1:
			bpy.ops.wm.append(
				filepath="WorldAndNormalMaterial.blend",
				directory=str(Path.joinpath(dir, "WorldAndNormalMaterial.blend", "World")),
				filename="NormalColorWorld"
			)


		default_world = scene.world
		scene.world = bpy.data.worlds["NormalColorWorld"]

		default_display_device = scene.display_settings.display_device
		scene.display_settings.display_device = "XYZ"
		default_view_transform = scene.view_settings.view_transform
		scene.view_settings.view_transform = "Raw"
		default_renderengine = scene.render.engine
		scene.render.engine = "CYCLES"
		scene.view_layers[0].material_override = bpy.data.materials["NormalFromCamera"]
		default_transparency = scene.render.film_transparent
		scene.render.film_transparent = False

		if bpy.data.is_saved:
			path = Path(bpy.data.filepath)
			path = path.parent
			scene.render.filepath = os.path.join(str(path), "Normal.8.png")
		else:
			scene.render.filepath = os.path.join(default_outputpath, "Normal.8.png")

		bpy.ops.render.render(write_still=True)

		scene.world = default_world
		scene.display_settings.display_device = default_display_device
		scene.view_settings.view_transform = default_view_transform
		scene.render.engine = default_renderengine
		scene.view_layers[0].material_override = None
		scene.render.film_transparent = default_transparency
		scene.render.filepath = default_outputpath




		return{'FINISHED'}

class CLONK_PT_action(bpy.types.Panel):
	bl_label = "Action Attach Display"
	bl_space_type = "VIEW_3D"
	bl_region_type = "UI"
	
	@classmethod
	def poll(cls, context):
		ob = bpy.context.object
		if not ob:
			return

		try:
			action = ob.animation_data.action
		except AttributeError:
			action = None
		if action is not None:
			return True
 
	def draw(self, context):
		ob = bpy.context.object
		if not ob:
			return
		layout = self.layout

		try:
			action = ob.animation_data.action
		except AttributeError:
			action = None
		if action is not None:
			layout.prop(ob.animation_data.action, 'clonkAttachMesh')
			layout.prop(ob.animation_data.action, 'clonkAttachBone')
			layout.prop(ob.animation_data.action, 'clonkAttachBone2')
			layout.prop(ob.animation_data.action, 'clonkAttachTransformation')
			layout.prop(ob.animation_data.action, 'clonkAttachAction')
			
class CLONK_PT_export(bpy.types.Panel):
	bl_label = "Clonk Export"
	bl_space_type = "VIEW_3D"
	bl_region_type = "UI"
	
	@classmethod
	def poll(cls, context):
		if context.object is None:
			return
		if context.object.type == "MESH":
			return True
		if context.object.type == "ARMATURE":
		   if len(context.object.children):
			   obj = context.object.children[0]
			   if obj.type == "MESH":
				   return True
 
	def draw(self, context):
		ob = bpy.context.object
		if not ob:
			return
		layout = self.layout
		
		layout.label(text="Clonk Exporter v"+".".join(str(s) for s in bl_info["version"]))
		
		if ob.type == "ARMATURE":
			if len(ob.children):
			   ob = ob.children[0]
		if ob.type == 'MESH':
			layout.prop(ob, 'clonkExportPath')
			layout.prop(ob, 'clonkExportActionFile')
			layout.prop(ob, 'clonkExportName')
			layout.prop(ob, 'clonkExportSkeletonName')
			layout.operator("clonk.export_mesh")
			layout.operator("clonk.export_skeleton_all")
				

def getBoneFromObject(object_name, bone_name):
	# get the object given by object_name
	attachMesh = bpy.data.objects.get(object_name)
	
	# get the armature of this object
	if attachMesh:
		attachArmature = attachMesh.parent
	else:
		attachArmature = None
		
	# get the bone given by bone_name
	if attachArmature:
		attachBone = attachArmature.pose.bones.get(bone_name)
	else:
		attachBone = None
	return attachMesh, attachArmature, attachBone
 

def my_handler(scene):
	global clonkArmature
	global clonkArmatureHelper
	if clonkArmature == None:
			return

	# get the currently selected object
	if bpy.context.object:
		ob = bpy.context.object
	else:
		return

	if clonkArmature and clonkArmatureHelper:
		# test if the Armature and the CONTROL_body have the same action
		if clonkArmature.animation_data and clonkArmature.animation_data.action and clonkArmatureHelper.animation_data and clonkArmatureHelper.animation_data.action:
			equal = (clonkArmature.animation_data.action == clonkArmatureHelper.animation_data.action)
		else:
			equal = False
		
		# if they are not equal, make them equal!
		if not equal:
			# if the user has selected the Armature object, copy from this
			if ob == clonkArmature:
				print("Copy animation from Armature to helper")
				clonkArmatureHelper.animation_data.action = clonkArmature.animation_data.action
			# if not, copy the other way around
			else:
				print("Copy animation from Helper to Armature")
				clonkArmature.animation_data.action = clonkArmatureHelper.animation_data.action
	
	# try to get the current action of the Clonk's Armature
	if clonkArmature.animation_data:
		# get the action
		action = clonkArmature.animation_data.action
		# and create a hash from the metadata
		hash = json.dumps([action.name, action.clonkAttachMesh, action.clonkAttachBone, action.clonkAttachBone2, action.clonkAttachTransformation, action.clonkAttachAction])
	else:
		# if not set both to None
		action = None
		hash = None
	
	# if the hash has changed, we have to update the attached mesh
	if scene.attachHash != hash:
		
		# if there is an old mesh, we have to remove it
		if scene.attachHash != "":
			# get the metadata
			action_name, object_name, source_bone, target_bone, transformation, attach_action = json.loads(scene.attachHash)
			# get the associated objects
			attachMesh, attachArmature, attachBone = getBoneFromObject(object_name, target_bone)
			
			# if the bone has been found
			if attachBone is not None:
				constraintList = attachBone.constraints
				if len(constraintList):
					constraintList.remove(constraintList[-1])

			if attachMesh:
				# hide it in the layer 10
				#attachMesh.layers[10] = False
				attachMesh.hide_set(True)
				# and reset the transformation
				applyTransformation(attachMesh, None)
			
			scene.attachHash = ""
			
		# get the new metadata
		action_name, object_name, source_bone, target_bone, transformation, attach_action = json.loads(hash)
		
		scene.attachHash = hash
		
		if object_name:
			attachMesh, attachArmature, attachBone = getBoneFromObject(object_name, target_bone)
		
			if attachMesh is None:
				print("ERROR: mesh %s not found" % object_name)
			elif attachArmature is None:
				print("ERROR: no armature found for mesh %s" % object_name)
			elif attachBone is None:
				print("ERROR: bone %s not found in armature %s(%s)" % (target_bone, attachArmature.name, object_name))
				
			if attachMesh and attachArmature and attachBone:
				print(attachMesh, attachMesh.hide_viewport)
				# show the mesh in layer 10
				#attachMesh.layers[10] = True
				attachMesh.hide_set(False)
				
				if attach_action:
					attach_action = bpy.data.actions.get(attach_action)
				if attach_action:
					attachArmature.animation_data.action = attach_action
				# or reset the action
				else:
					try:
						attachArmature.animation_data.action = None
					except AttributeError:
						pass

				if action.clonkAttachTransformation:
					try:
						applyTransformation(attachMesh, action.clonkAttachTransformation)
					except Exception as err:
						print("ERROR: transform is not valid:", action.clonkAttachTransformation)
						print(err)
						applyTransformation(attachMesh, None)
				else:
					# the default is also a resetted transformation
					applyTransformation(attachMesh, None)
				
				constraintList = attachBone.constraints
				
				# and add a copy transfroms constraint with the target bone from the Clonk's Armature
				constraint = constraintList.new(type='COPY_TRANSFORMS')
				constraint.target = clonkArmature
				constraint.subtarget = action.clonkAttachBone


def getBonesForControl(control):
	if control.endswith(".R"):
		bones = getBonesForControl2(control.replace(".R", ".L"))
		bones = [bone.replace(".L", ".R") for bone in bones]
	else:
		bones = getBonesForControl2(control)
	return bones

def getBonesForControl2(control):
	# a foot will take the whole leg
	if control == "mainfoot.L":
		return ["skeleton_leg_upper.L", "skeleton_leg_lower.L", "skeleton_foot_ball.L", "skeleton_foot_tip.L"]
	# a hand takes thw whole arm
	if control == "hand.L":
		return ["skeleton_arm_upper.L", "skeleton_arm_lower.L", "skeleton_arm_hand.L"]
	# the head
	if control == "head":
		return ["skeleton_head"]
	# the eyes
	if control == "eyes_target":
		return ["eye.L", "eye.R"]
	
	# the thumb
	if control == "thumb.L":
		return ["skeleton_hand_digit1.L", "skeleton_hand_digit2.L", "skeleton_hand_digit3.L"]
	# index finger
	if control == "index.L":
		return ["skeleton_hand_index1.L", "skeleton_hand_index2.L", "skeleton_hand_index3.L"]
	# middle finger
	if control == "middle.L":
		return ["skeleton_hand_middle1.L", "skeleton_hand_middle2.L", "skeleton_hand_middle3.L"]
	# ring finger
	if control == "ring.L":
		return ["skeleton_hand_ring1.L", "skeleton_hand_ring2.L", "skeleton_hand_ring3.L"]
	# little finger
	if control == "little.L":
		return ["skeleton_hand_small1.L", "skeleton_hand_small2.L", "skeleton_hand_small3.L"]
	
	if control == "body":
		return ["RootB"]
	if control == "body2":
		return ["skeleton_body"]


def main(context):
	# initalize the attachHash if it is not present yet
	scene = bpy.context.scene
	
	scene.attachHash = ""
			
	if scene.attachHash is not None:
		scene.attachHash = scene.attachHash+" "


class InitOperator(bpy.types.Operator):
	"""Tooltip"""
	bl_idname = "clonk.init_operator"
	bl_label = "Init addon Operator"

	def execute(self, context):
		main(context)
		return {'FINISHED'}


registered_classes = [
report.CLONK_MT_mini_report,
InitOperator,
ClonkImageLoadOperator,
CLONK_PANEL_PT_material,
OBJECT_OT_Button,
OBJECT_OT_Button2,
CLONK_PT_action_export,
CLONK_PT_action,
CLONK_PT_export,
Clonk_Render_PT,
NormalRender_OT_Button,
]

def register():
	for class_to_register in registered_classes:
		bpy.utils.register_class(class_to_register)
	

	bpy.app.handlers.frame_change_pre.append(my_handler)

	bpy.types.Scene.attachHash = bpy.props.StringProperty(name="attachHash")


	# Define an RNA prop for every object
	bpy.types.Object.clonkExportActionFile = bpy.props.StringProperty(
		name="Action.txt",
		default="",
		subtype='FILE_PATH')

	bpy.types.Object.clonkExportPath = bpy.props.StringProperty(
		name="//",
		default="",
		subtype='FILE_PATH')

	bpy.types.Object.clonkExportName = bpy.props.StringProperty(
		name="Export Mesh Name",
		description="The name to be used when exporting the object, e.g. Graphics.mesh",
		default="Graphics")
		
	bpy.types.Object.clonkExportSkeletonName = bpy.props.StringProperty(
		name="Export Skeleton Name",
		description="The name to be used when exporting the object, e.g. Clonk.skeleton",
		default="Clonk")

	bpy.types.Action.clonkActionDoExport = bpy.props.BoolProperty(
		name="Export",
		description="Whether to export this action.",
		default=True)
	bpy.types.Action.clonkActionExportName = bpy.props.StringProperty(
		name="Export Name",
		description="When set export under a different name.",
		default="")
	bpy.types.Action.clonkActionStart = bpy.props.IntProperty(
		name="Start",
		min=-1,
		description="Define the frame number where to start the action. When -1 select automatically.",
		default=-1)
	bpy.types.Action.clonkActionEnd = bpy.props.IntProperty(
		name="End",
		min=-1,
		description="Define the frame number where to end the action. When -1 select automatically.",
		default=-1)
		
	bpy.types.Action.clonkAttachMesh = bpy.props.StringProperty(
		name="Attach Mesh",
		description="The name of an object which should be attached to the Clonk during this action.",
		default="")
	bpy.types.Action.clonkAttachBone = bpy.props.StringProperty(
		name="Parent Bone",
		description="Which bone of the Clonk to use.",
		default="")
	bpy.types.Action.clonkAttachBone2 = bpy.props.StringProperty(
		name="Child Bone",
		description="Which bone of the tool to use.",
		default="")
	bpy.types.Action.clonkAttachTransformation = bpy.props.StringProperty(
		name="Transformation",
		description="Optinal a transformation to apply when attaching the mesh.",
		default="")
	bpy.types.Action.clonkAttachAction = bpy.props.StringProperty(
		name="Action",
		description="Optinal an action to select in the child mesh.",
		default="")

	bpy.types.Material.clonkAmbient = bpy.props.FloatVectorProperty(
		name="ambient", 
		subtype='COLOR', 
		min=0,
		max=1,
		size=4,
		default=[0.5,0.5,0.5,1.0])
	bpy.types.Material.clonkDiffuse = bpy.props.FloatVectorProperty(
		name="diffuse", 
		subtype='COLOR', 
		min=0,
		max=1,
		size=4,
		update=MaterialChanged,
		default=[1.0,1.0,1.0,1.0])
	bpy.types.Material.clonkSpecular = bpy.props.FloatVectorProperty(
		name="specular", 
		subtype='COLOR', 
		min=0,
		max=1,
		size=4,
		default=[0.0,0.0,0.0,1.0])
	bpy.types.Material.clonkSpecularSize = bpy.props.IntProperty(
		name="specular size", 
		min=1,
		max=255,
		default=12)
	bpy.types.Material.clonkEmissive = bpy.props.FloatVectorProperty(
		name="emissive", 
		subtype='COLOR', 
		min=0,
		max=1,
		size=4,
		default=[0.0,0.0,0.0,1.0])
	bpy.types.Material.clonkReceiveShadows = bpy.props.BoolProperty(
		name="receive_shadows", 
		default=True)    
	bpy.types.Material.clonkTexture = bpy.props.PointerProperty(
		type=bpy.types.Image,
		name="texture", 
		update=MaterialChanged,
		)


def unregister():
	if len(bpy.app.handlers.frame_change_pre) > 0:
		bpy.app.handlers.frame_change_pre.remove(my_handler)

	for class_to_register in registered_classes:
		bpy.utils.unregister_class(class_to_register)

	del bpy.types.Scene.attachHash
	del bpy.types.Action.clonkAttachAction
	del bpy.types.Action.clonkAttachTransformation
	del bpy.types.Action.clonkAttachBone2
	del bpy.types.Action.clonkAttachBone
	del bpy.types.Action.clonkAttachMesh
	del bpy.types.Action.clonkActionEnd
	del bpy.types.Action.clonkActionStart
	del bpy.types.Action.clonkActionExportName
	del bpy.types.Action.clonkActionDoExport
	del bpy.types.Object.clonkExportSkeletonName
	del bpy.types.Object.clonkExportName
	del bpy.types.Object.clonkExportActionFile

	del bpy.types.Material.clonkAmbient
	del bpy.types.Material.clonkDiffuse
	del bpy.types.Material.clonkSpecular
	del bpy.types.Material.clonkSpecularSize
	del bpy.types.Material.clonkEmissive
	del bpy.types.Material.clonkReceiveShadows
	del bpy.types.Material.clonkTexture



if __name__ == "__main__":
	register()