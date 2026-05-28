import site
import sys
sys.path.append(site.USER_SITE)
import bpy
import os
from PIL import Image
import builtins
import re

class ConsoleColorizer:
    # Define rules using HTML-style hex codes
    RAW_RULES = [
        (r'(?:^|[\r\n])\?', "#913dff"),  # Light Cyan
        (r'(?:^|[\r\n])\>', "#3dabff"),  # Light Cyan
        (r'(?:^|[\r\n])\~', "#7ec7ff"),  # Light Cyan
        (r'(?:^|[\r\n])\+', "#39b639"),  # Light Green
        (r'(?:^|[\r\n])\-', "#db8d26"), 
        (r'(?:^|[\r\n])\!', "#c23a3a"), 
        (r'(?:^|[\r\n])(?:RuntimeError|Traceback|  File "|[A-Z][a-z]*Error|)', "#c23a3a"), 
        (r'(?:^|[\r\n])(?:Location|          \^)', "#db8d26"), 
    ]

    def __init__(self):
        self.active = sys.stdout.isatty()
        self.color_rules = self._compile_rules(self.RAW_RULES)
        if self.active:
            self.original_print = print
            self._hook_print()

    def _hook_print(self):
        def wrapped_print(*args, **kwargs):
            sep = kwargs.get('sep', ' ')
            end = kwargs.get('end', '\n')
            text = sep.join(str(arg) for arg in args)

            colored_output = self._colorize_text(text)
            for line in colored_output.splitlines():
                self.original_print(line, end=end)

        builtins.print = wrapped_print

    def _compile_rules(self, raw_rules):
        compiled = []
        for pattern_str, hex_color in raw_rules:
            regex = re.compile(pattern_str)
            ansi_color = self._hex_to_ansi(hex_color)
            compiled.append((regex, ansi_color))
        return compiled

    def _hex_to_ansi(self, hex_color):
        """Convert #RRGGBB hex color to ANSI 24-bit escape code."""
        hex_color = hex_color.lstrip('#')
        r, g, b = int(hex_color[0:2], 16), int(hex_color[2:4], 16), int(hex_color[4:6], 16)
        return f'\033[38;2;{r};{g};{b}m'

    def _colorize_text(self, text):
        lines = text.splitlines()
        colored_lines = []

        for line in lines:
            colored_line = line
            for pattern, color in self.color_rules:
                if pattern.match(line):
                    colored_line = f"{color}{line}\033[0m"
                    break
            colored_lines.append(colored_line)

        return "\n".join(colored_lines)
ConsoleColorizer()




def set_viewport_clip_end(clip_end=10000):
    screen = bpy.context.screen
    if screen is None:
        print("No screen context available (likely running in background mode). Skipping viewport clip end setup.")
        return
    for area in screen.areas:
        if area.type == 'VIEW_3D':
            for space in area.spaces:
                if space.type == 'VIEW_3D':
                    space.clip_end = clip_end

def process_texture(file_path, save_folder):
    try:
        with Image.open(file_path) as img:
            if img.size != (1024, 1024):
                print(f"![process_texture] Skipping {file_path}: Not 1024x1024.")
                return
            base_name = os.path.splitext(os.path.basename(file_path))[0]
            suffix = "_M.png" if file_path.endswith("_M.png") else "_BC.png"
            split_filename = os.path.join(save_folder, f"{base_name}_Split{suffix}")
            eye_filename = os.path.join(save_folder, f"{base_name}_Eye{suffix}")
            mouth_filename = os.path.join(save_folder, f"{base_name}_Mouth{suffix}")
            create_body_texture(img, split_filename)
            create_eye_texture(img, eye_filename)
            create_mouth_texture(img, mouth_filename)
    except Exception as e:
        print(f"Error processing {file_path}: {e}")

def create_body_texture(img, output_path):
    body_texture = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    body_texture.paste(img.crop((0, 0, 600, 1024)), (0, 0))
    body_texture.save(output_path)
    print(f"+[create_body_texture] Saved converted body texture as \"{output_path}\"")

def create_eye_texture(img, output_path):
    eye_width = 204.5
    eye_height = 1024/6
    eye_column_height = eye_height*4
    right_column = img.crop((1024-eye_width, 0, 1024, eye_column_height))
    left_column = img.crop((1024-(eye_width*2), 0, 1024-eye_width, eye_column_height))
    right_column = scale_image(right_column, 1024)
    left_column = scale_image(left_column, 1024)
    eye_texture = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    eye_texture.paste(right_column, (768 - right_column.width // 2, 0))
    eye_texture.paste(left_column, (256 - left_column.width // 2, 0))
    eye_texture.save(output_path)
    print(f"+[create_eye_texture] Saved converted eye texture as \"{output_path}\"")

def create_mouth_texture(img, output_path):
    mouth_width = 204.5
    mouth_height = 1024/6
    segments = [
        img.crop((1024-(mouth_width),   1024-(mouth_width),   1024,               1024)),
        img.crop((1024-(mouth_width*2), 1024-(mouth_width),   1024-(mouth_width), 1024)),
        img.crop((1024-(mouth_width),   1024-(mouth_width*2), 1024,               1024-(mouth_width))),
        img.crop((1024-(mouth_width*2), 1024-(mouth_width*2), 1024-(mouth_width), 1024-(mouth_width))),
    ]
    processed_segments = []
    for segment in segments:
        segment = scale_image(segment, 512)
        left = (segment.width - 512) // 2
        segment = segment.crop((left, 0, left + 512, 512))
        processed_segments.append(segment)
    mouth_texture = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    mouth_texture.paste(processed_segments[3], (0, 0))
    mouth_texture.paste(processed_segments[2], (512, 0))
    mouth_texture.paste(processed_segments[1], (0, 512))
    mouth_texture.paste(processed_segments[0], (512, 512))
    mouth_texture.save(output_path)
    print(f"+[create_mouth_texture] Saved converted mouth texture as \"{output_path}\"")

def scale_image(img, target_height):
    aspect_ratio = img.width / img.height
    new_width = int(target_height * aspect_ratio)
    return img.resize((new_width, target_height), Image.LANCZOS)

def import_psk(psk_path):
    # Requires Unreal PSK importer installed
    bpy.ops.import_scene.psk(filepath=psk_path)

def rename_armature(new_name="Armature"):
    for obj in bpy.data.objects:
        if obj.type == 'ARMATURE':
            obj.name = new_name

def create_and_apply_material(maribo_folder, maribo_name):
    # Load props and textures, create material, apply to mesh
    pass # Fill in as needed

def select_armature_and_mesh():
    bpy.ops.object.select_all(action='DESELECT')
    for obj in bpy.data.objects:
        if obj.type in ['ARMATURE', 'MESH']:
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj

def export_fbx(output_path):
    bpy.ops.export_scene.fbx(
        filepath=output_path,
        use_selection=True,
        # Set other options for "PlapWorld" preset as needed
    )

def process_maribo_folder(maribo_path, maribo_name):
    textures_path = os.path.join(maribo_path, "textures")
    mesh_path = os.path.join(maribo_path, "mesh")
    materials_path = os.path.join(maribo_path, "materials")
    meshes_output_dir = os.path.join(maribo_path, "meshes")
    os.makedirs(meshes_output_dir, exist_ok=True)
    # Texture conversion
    for file in os.listdir(textures_path):
        if any(ignored in file for ignored in ["_Split_", "_Eye_", "_Mouth_", "Converted_"]):
            continue
        if file.endswith("_M.png") or file.endswith("_BC.png"):
            file_path = os.path.join(textures_path, file)
            save_folder = textures_path.replace("textures", "converted_textures", 1)
            os.makedirs(save_folder, exist_ok=True)
            process_texture(file_path, save_folder)
    # Mesh conversion
    mesh_files = [f for f in os.listdir(mesh_path) if f.endswith('.psk')]
    for mesh_file in mesh_files:
        psk_path = os.path.join(mesh_path, mesh_file)
        output_fbx = os.path.join(meshes_output_dir, f"{maribo_name}_Output.fbx")
        bpy.ops.wm.read_homefile(use_empty=True)  # New file
        set_viewport_clip_end()
        import_psk(psk_path)
        rename_armature()
        create_and_apply_material(maribo_path, maribo_name)
        select_armature_and_mesh()
        export_fbx(output_fbx)
        # Save .blend file
        blend_path = os.path.join(mesh_path, f"{maribo_name}.blend")
        bpy.ops.wm.save_as_mainfile(filepath=blend_path)

def main(base_folder):
    for maribo_name in os.listdir(base_folder):
        maribo_path = os.path.join(base_folder, maribo_name)
        if not os.path.isdir(maribo_path):
            continue
        textures_path = os.path.join(maribo_path, "textures")
        mesh_path = os.path.join(maribo_path, "mesh")
        materials_path = os.path.join(maribo_path, "materials")
        if not (os.path.isdir(textures_path) and os.path.isdir(mesh_path) and os.path.isdir(materials_path)):
            continue
        if not "wizbunny" in maribo_name.lower():
            continue
        print(f"\n+ Processing maribo folder: \"{maribo_path}\"")
        process_maribo_folder(maribo_path, maribo_name)

if __name__ == "__main__":
    import sys
    argv = sys.argv
    if '--' in argv:
        base_folder = argv[argv.index('--') + 1]
    else:
        base_folder = os.path.dirname(os.path.realpath(__file__))
    main(base_folder)

if 1 == 2:
    def process_pal(base_folder):
        # Iterate only direct children of base_folder
        for maribo_name in os.listdir(base_folder):
            maribo_path = os.path.join(base_folder, maribo_name)
            if not os.path.isdir(maribo_path):
                continue

            # Check for required subfolders
            textures_path = os.path.join(maribo_path, "textures")
            mesh_path = os.path.join(maribo_path, "mesh")
            materials_path = os.path.join(maribo_path, "materials")

            if not (os.path.isdir(textures_path) and os.path.isdir(mesh_path) and os.path.isdir(materials_path)):
                continue
            
            if not "wizbunny" in maribo_name.lower():
                continue

            print(f"\n+ Processing maribo folder: {maribo_path}")  # Debugging

            # Process files in textures subfolder
            for file in os.listdir(textures_path):
                if any(ignored in file for ignored in ["_Split_", "_Eye_", "_Mouth_", "Converted_"]):
                    print(f"Skipping {file}: Contains ignored keyword.")
                    continue

                if file.endswith("_M.png") or file.endswith("_BC.png"):
                    file_path = os.path.join(textures_path, file)
                    save_folder = textures_path.replace("textures", "converted_textures", 1)
                    os.makedirs(save_folder, exist_ok=True)
                    process_texture(file_path, save_folder)

            mesh_files = [f for f in os.listdir(mesh_path) if f.endswith('.psk')]
            if mesh_files:
                blender_exe = r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe"  # Update path as needed
                blender_script = os.path.join(os.path.dirname(__file__), "blender_convert.py")
                meshes_output_dir = os.path.join(maribo_path, "meshes")
                os.makedirs(meshes_output_dir, exist_ok=True)
                for mesh_file in mesh_files:
                    maribo_name = os.path.splitext(mesh_file)[0]
                    psk_path = os.path.join(mesh_path, mesh_file)
                    output_fbx = os.path.join(meshes_output_dir, f"{maribo_name}_Output.fbx")
                    # Launch Blender in background mode to process mesh
                    cmd = f'"{blender_exe}" --background --python "{blender_script}" -- "{psk_path}" "{maribo_name}" "{maribo_path}" "{output_fbx}"'
                    print(f"Running Blender for mesh conversion: {cmd}")
                    os.system(cmd)

    def process_texture(file_path, save_folder):
        try:
            with Image.open(file_path) as img:
                if img.size != (1024, 1024):
                    print(f"![process_texture] Skipping {file_path}: Not 1024x1024.")
                    return

                base_name = os.path.splitext(os.path.basename(file_path))[0]
                suffix = "_M.png" if file_path.endswith("_M.png") else "_BC.png"

                # Define new file paths
                split_filename = os.path.join(save_folder, f"{base_name}_Split{suffix}")
                eye_filename = os.path.join(save_folder, f"{base_name}_Eye{suffix}")
                mouth_filename = os.path.join(save_folder, f"{base_name}_Mouth{suffix}")

                create_body_texture(img, split_filename)
                create_eye_texture(img, eye_filename)
                create_mouth_texture(img, mouth_filename)

        except Exception as e:
            print(f"Error processing {file_path}: {e}")

    def create_body_texture(img, output_path):
        body_texture = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
        body_texture.paste(img.crop((0, 0, 600, 1024)), (0, 0))
        body_texture.save(output_path)
        print(f"+[create_body_texture] Saved converted body texture as \"{output_path}\"")


    def create_eye_texture(img, output_path):

        eye_width = 204.5
        eye_height = 1024/6
        eye_column_height = eye_height*4

        right_column = img.crop((1024-eye_width, 0, 1024, eye_column_height))
        left_column = img.crop((1024-(eye_width*2), 0, 1024-eye_width, eye_column_height))

        left_column_center = 1024-(eye_width*1.5)
        right_column_center = 1024-(eye_width*0.5)

        ### SET THE CURSOR TO y=1.0 SO IT SCALES FROM TOP LEFT!!!!

        scale_factor = 1024/eye_column_height
        # Resulting scale factor ends up being

        # 716.5 gets scaled up by the same amount as the change in size from maribo texture -> pal texture
        # Ends up being at , need to move to 256
        left_colum_move = ((left_column_center*scale_factor) - 256) *-1
        right_colum_move = ((left_column_center*scale_factor) - 256) *-1

        right_column = scale_image(right_column, 1024)
        left_column = scale_image(left_column, 1024)

        eye_texture = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
        eye_texture.paste(right_column, (768 - right_column.width // 2, 0))
        eye_texture.paste(left_column, (256 - left_column.width // 2, 0))
        eye_texture.save(output_path)
        print(f"+[create_eye_texture] Saved converted eye texture as \"{output_path}\"")


    def create_mouth_texture(img, output_path):
        mouth_width = 204.5
        mouth_height = 1024/6
        segments = [
            img.crop((1024-(mouth_width),   1024-(mouth_width),   1024,               1024)),
            img.crop((1024-(mouth_width*2), 1024-(mouth_width),   1024-(mouth_width), 1024)),
            img.crop((1024-(mouth_width),   1024-(mouth_width*2), 1024,               1024-(mouth_width))),
            img.crop((1024-(mouth_width*2), 1024-(mouth_width*2), 1024-(mouth_width), 1024-(mouth_width))),
        ]

        #~ if "_M.png" not in output_path:
            #~ corners = [
                #~ img.getpixel((1023, 1023)),
                #~ img.getpixel((614, 1023)),
                #~ img.getpixel((614, 684)),
                #~ img.getpixel((1023, 684)),
            #~ ]
        #~ else:
            #~ corners = []

        processed_segments = []
        for segment in segments:
            segment = scale_image(segment, 512)
            left = (segment.width - 512) // 2
            segment = segment.crop((left, 0, left + 512, 512))
            processed_segments.append(segment)

        mouth_texture = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
        mouth_texture.paste(processed_segments[3], (0, 0))
        mouth_texture.paste(processed_segments[2], (512, 0))
        mouth_texture.paste(processed_segments[1], (0, 512))
        mouth_texture.paste(processed_segments[0], (512, 512))
        mouth_texture.save(output_path)
        print(f"+[create_mouth_texture] Saved converted mouth texture as \"{output_path}\"")


    def scale_image(img, target_height):
        aspect_ratio = img.width / img.height
        new_width = int(target_height * aspect_ratio)
        return img.resize((new_width, target_height), Image.LANCZOS)

    if __name__ == "__main__":
        folder_path = os.path.dirname(os.path.realpath(__file__))
        process_pal(folder_path)
