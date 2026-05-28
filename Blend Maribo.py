import os
from PIL import Image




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
    print("GREETINGS MOTHER")
    folder_path = os.path.dirname(os.path.realpath(__file__))
    process_pal(folder_path)
