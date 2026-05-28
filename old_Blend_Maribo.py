bl_info = {
    "name": "Process Maribos",
    "blender": (4, 3, 2),
    "category": "Object",
    "version": (1, 0),
    "author": "Your Name",
    "description": "Automates processing of Maribo folders",
}

import bpy
import os

class PROCESS_MARIBOS_OT_operator(bpy.types.Operator):
    bl_idname = "object.process_maribos"
    bl_label = "Process Maribos"
    bl_description = "Process Maribo folders in the specified directory"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        base_directory = "C:\\Modding\\Palworld\\Maribos"
        print(f"Base directory: {base_directory}")  # Debugging

        maribo_folders = [os.path.join(base_directory, f) for f in os.listdir(base_directory) if os.path.isdir(os.path.join(base_directory, f))]
        print(f"Found {len(maribo_folders)} Maribo folders to process.")  # Debugging

        for maribo_folder in maribo_folders:
            print(f"\nProcessing folder: {maribo_folder}")  # Debugging
            self.process_maribo_folder(maribo_folder)

        return {'FINISHED'}

    def process_maribo_folder(self, maribo_folder):
        mesh_folder = os.path.join(maribo_folder, "Mesh")
        textures_folder = os.path.join(maribo_folder, "Textures")

        # Check for .psk file
        psk_files = [f for f in os.listdir(mesh_folder) if f.endswith('.psk')]
        if not psk_files:
            print(f"  {maribo_folder} is missing .psk file and has been skipped.")  # Debugging
            return

        for psk_file in psk_files:
            current_maribo = os.path.splitext(psk_file)[0]
            blend_file = os.path.join(mesh_folder, f"{current_maribo}.blend")
            print(f"Trying {current_maribo}")

            # Check if .blend file already exists
            if os.path.exists(blend_file):
                print(f"  {current_maribo} has a .blend file and has been skipped.")  # Debugging
                continue

            # Check for required textures
            base_texture = os.path.join(textures_folder, f"T_{current_maribo}_BC.png")
            meta_texture = os.path.join(textures_folder, f"T_{current_maribo}_M.png")

            if not os.path.exists(base_texture):
                print(f"  {current_maribo} is missing base texture (T_{current_maribo}_BC.png).")  # Debugging
            if not os.path.exists(meta_texture):
                print(f"  {current_maribo} is missing meta texture (T_{current_maribo}_M.png).")  # Debugging

            if not os.path.exists(base_texture) or not os.path.exists(meta_texture):
                print(f"  {current_maribo} is missing textures and has been skipped.")  # Debugging
                continue


            # Switch to the "Layout" workspace (ensure it exists)
            for workspace in bpy.data.workspaces:
                if workspace.name == "Layout":
                    bpy.context.window.workspace = workspace
                    break

            # Import .psk file
            input_psk = str(os.path.join(mesh_folder, psk_file)).replace("\\", "\\\\")
            print(f"  Importing PSK file: {input_psk}")  # Debugging
            bpy.ops.wm.read_homefile(use_empty=True)
            bpy.ops.import_scene.psk(  filepath = input_psk )

            return

            # Ensure there is an active object
            if bpy.context.selected_objects:
                obj = bpy.context.selected_objects[0]
                bpy.context.view_layer.objects.active = obj  # Set as active object
                obj.select_set(True)  # Ensure it's selected
                bpy.ops.object.mode_set(mode='EDIT')  # Now safe to enter edit mode
            else:
                print(f"  No objects were imported from {input_psk}, skipping.")  # Debugging
                return





            # Setup material
            obj = bpy.context.selected_objects[0]
            if obj.data.materials:
                material = obj.data.materials[0]
                print(f"  Setting up material for {current_maribo}.")  # Debugging
                self.setup_material(material, base_texture, meta_texture)

                # Check for additional materials
                if len(obj.data.materials) > 1:
                    print(f"  {current_maribo} has additional materials. Please check manually.")  # Debugging
                    # Here you can add a pause or alert for the user

            # Save .blend file
            print(f"  Saving .blend file: {blend_file}")  # Debugging
            bpy.ops.wm.save_as_mainfile(filepath=blend_file)

    def setup_material(self, material, base_texture_path, meta_texture_path):
        # Enable Use Nodes
        material.use_nodes = True
        nodes = material.node_tree.nodes

        # Clear default nodes
        for node in nodes:
            nodes.remove(node)

        # Create Principled BSDF node
        bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
        bsdf.location = (0, 0)

        # Create Base Texture node
        base_texture = nodes.new(type='ShaderNodeTexImage')
        base_texture.location = (-300, 300)
        base_texture.image = bpy.data.images.load(base_texture_path)
        print(f"    Loaded base texture: {base_texture_path}")  # Debugging

        # Create Meta Texture node
        meta_texture = nodes.new(type='ShaderNodeTexImage')
        meta_texture.location = (-300, 0)
        meta_texture.image = bpy.data.images.load(meta_texture_path)
        meta_texture.image.colorspace_settings.name = 'Non-Color'
        print(f"    Loaded meta texture: {meta_texture_path}")  # Debugging

        # Create Separate RGB node
        separate_rgb = nodes.new(type='ShaderNodeSeparateRGB')
        separate_rgb.location = (-100, 0)

        # Connect nodes
        links = material.node_tree.links
        links.new(base_texture.outputs['Color'], bsdf.inputs['Base Color'])
        links.new(meta_texture.outputs['Color'], separate_rgb.inputs['Image'])
        links.new(separate_rgb.outputs['R'], bsdf.inputs['Metallic'])
        links.new(separate_rgb.outputs['G'], bsdf.inputs['Roughness'])
        print("    Connected material nodes.")  # Debugging

def remove_existing_buttons():
    """Remove all existing 'Process Maribos' buttons from the Edit menu."""
    edit_menu = bpy.types.TOPBAR_MT_edit
    for item in edit_menu.__annotations__.get("layout", []):
        if hasattr(item, "operator") and item.operator == PROCESS_MARIBOS_OT_operator.bl_idname:
            edit_menu.remove(item)

def menu_func(self, context):
    self.layout.operator(PROCESS_MARIBOS_OT_operator.bl_idname)

def register():
    # Remove existing buttons before adding a new one
    remove_existing_buttons()
    bpy.utils.register_class(PROCESS_MARIBOS_OT_operator)
    bpy.types.TOPBAR_MT_edit.append(menu_func)
    print("Process Maribos addon registered.")  # Debugging

def unregister():
    bpy.utils.unregister_class(PROCESS_MARIBOS_OT_operator)
    remove_existing_buttons()
    print("Process Maribos addon unregistered.")  # Debugging

if __name__ == "__main__":
    register()