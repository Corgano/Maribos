import os
from PIL import Image

def process_textures(base_folder):
    # Walk through the folder and subfolders to find relevant images
    for root, _, files in os.walk(base_folder):
        # Ignore any folder named "converted_textures"
        if "converted_textures" in root.split(os.sep):
            continue

        # Ensure we're only processing images inside a "textures" folder
        if "textures" not in root.split(os.sep):
            continue

        for file in files:
            if any(ignored in file for ignored in ["_Split_", "_Eye_", "_Mouth_", "Converted_"]):
                print(f"Skipping {file}: Contains ignored keyword.")
                continue

            if file.endswith("_M.png") or file.endswith("_BC.png"):
                file_path = os.path.join(root, file)
                save_folder = root.replace("textures", "converted_textures", 1)
                os.makedirs(save_folder, exist_ok=True)  # Ensure converted folder exists
                process_texture(file_path, save_folder)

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

def scale_image(img, target_height):
    aspect_ratio = img.width / img.height
    new_width = int(target_height * aspect_ratio)
    return img.resize((new_width, target_height), Image.LANCZOS)

if __name__ == "__main__":
    folder_path = os.path.dirname(os.path.realpath(__file__))
    process_textures(folder_path)
