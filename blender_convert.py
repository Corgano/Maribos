import site
import sys
sys.path.append(site.USER_SITE)
import subprocess
import bpy, bmesh
import site, sys, time, traceback, os, re, builtins, math
from PIL import Image, ImageDraw
from mathutils import Vector, Euler, Matrix


class ConsoleColorizer:
    RAW_RULES = [
        (r'(?:^|[\r\n])[ \t]*\?', "#913dff"),
        (r'(?:^|[\r\n])[ \t]*>', "#3dabff"),
        (r'(?:^|[\r\n])[ \t]*~', "#7ec7ff"),
        (r'(?:^|[\r\n])[ \t]*\+', "#39b639"),
        (r'(?:^|[\r\n])[ \t]*-', "#db8d26"),
        (r'(?:^|[\r\n])[ \t]*!', "#c23a3a"),
        (r'(?:^|[\r\n])(?:RuntimeError|Traceback|  File "|[A-Z][a-z]*Error)', "#c23a3a"),
        (r'(?:^|[\r\n])(?:Location|          \^)', "#db8d26"),
    ]

    def __init__(self):
        self.active = sys.stdout.isatty()
        self.color_rules = self._compile_rules(self.RAW_RULES)

        # Check if already hooked
        if self.active and not getattr(builtins.print, "_is_colorized", False):
            print("\n++++ ConsoleColorizer initialized with color rules.")
            self.original_print = print
            self._hook_print()

    def _hook_print(self):
        def wrapped_print(*args, **kwargs):
            sep = kwargs.get('sep', ' ')
            end = kwargs.get('end', '\n')
            text = sep.join(str(arg) for arg in args)

            colored_output = self._colorize_text(text)
            lines = colored_output.split('\n')
            for idx, line in enumerate(lines):
                if idx < len(lines) - 1:
                    self.original_print(line, end='\n')
                else:
                    self.original_print(line, end=end)

        wrapped_print._is_colorized = True  # ✅ Tag the function
        builtins.print = wrapped_print

    def _compile_rules(self, raw_rules):
        compiled = []
        for pattern_str, hex_color in raw_rules:
            regex = re.compile(pattern_str)
            ansi_color = self._hex_to_ansi(hex_color)
            compiled.append((regex, ansi_color))
        return compiled

    def _hex_to_ansi(self, hex_color):
        hex_color = hex_color.lstrip('#')
        r, g, b = int(hex_color[0:2], 16), int(hex_color[2:4], 16), int(hex_color[4:6], 16)
        return f'\033[38;2;{r};{g};{b}m'

    def _colorize_text(self, text):
        lines = text.split('\n')
        colored_lines = []

        for line in lines:
            colored_line = line
            for pattern, color in self.color_rules:
                if pattern.match(line):
                    colored_line = f"{color}{line}\033[0m"
                    break
            #~  colored_lines.append(colored_line + '\n')

        return "".join(colored_lines)

ConsoleColorizer()

HEADLESS = bpy.app.background

if HEADLESS:
    print("+ Running in headless (background) mode")
    sys.stdout.flush()

# --- Enable PSK addon ---
try:
    addon_name = "io_scene_psk_psa"
    if addon_name not in bpy.context.preferences.addons:
        bpy.ops.preferences.addon_enable(module=addon_name)
        print(f"+ Enabled addon: {addon_name}")
    else:
        print(f"? Addon already enabled: {addon_name}")
except Exception as e:
    print(f"! Could not enable PSK addon via preferences.addon_enable: {e}")
    try:
        bpy.ops.extensions.package_enable(pkg_id=addon_name)
        print(f"+ Enabled extension: {addon_name}")
    except Exception as e2:
        print(f"! Could not enable PSK extension either: {e2}")
# -------------------------

maribo_filter = []
test_mode = False
force_mode = False
debug_level = 1

overwrite_existing_textures = True


body_split_x = 614               # px — split between body and eyes/mouth
eye_mouth_split_y = 682          # px — split between eyes and mouth
eye_scale = 1.5                  # image & UV scaling factor
mouth_scale = 3.0                # image & UV scaling factor
eye_h_adjust = 206                 # px — horizontal gap tweak between columns
mouth_h_adjust = -eye_h_adjust/2 # int(-eye_h_adjust / (mouth_scale / eye_scale) ) # px — horizontal gap tweak between columns
mouth_v_adjust = 0                 # px — vertical gap tweak between rows
mouth_h_translate = -47          # px — horizontal translation, after scaling and adjustment. TEXTURE ONLY, NOT UVS
mouth_v_translate = 0            # px — verticle translation, after scaling and adjustment. TEXTURE ONLY, NOT UVS

enable_step1 = True
enable_step2 = True
enable_step3 = True



indent = ""


def create_material_and_assign(mesh_object, material_name, base_color_path, mask_path, selected_faces, debug=1):
    print(f"~\t    Creating material: {material_name}{ '' if not selected_faces else f' and assigning {str(len(selected_faces))} UVs' }")

    # 🎨 Create or reuse material
    if material_name in bpy.data.materials:
        reuse = True
        mat = bpy.data.materials[material_name]
        if debug > 0:
            print(f"~ Reusing existing material: '{material_name}': {mat}")
    else:
        reuse = False
        mat = bpy.data.materials.new(name=material_name)
        mat.use_nodes = True
        if debug > 0:
            print(f"+ Created new material: '{material_name}': {mat}")

    # 🔧 Setup node tree only if missing or empty
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links

    if len(nodes) == 0 or "Principled BSDF" not in nodes or "ShaderNodeBsdfPrincipled" not in [n.bl_idname for n in nodes]:
        nodes.clear()

        output = nodes.new("ShaderNodeOutputMaterial")
        shader = nodes.new("ShaderNodeBsdfPrincipled")
        output.location = (300, 0)
        shader.location = (0, 0)
        links.new(shader.outputs['BSDF'], output.inputs['Surface'])

        if debug > 0:
            input_names = [inp.name for inp in shader.inputs]
            print(f"~ Principled BSDF inputs: [{', '.join(input_names)}]")

    else:
        shader = next((n for n in nodes if isinstance(n, bpy.types.ShaderNodeBsdfPrincipled)), None)
        if shader is None:
            print("! Warning: Principled BSDF node expected but not found.\n!!!!! CANNOT CONTINUE - RETURNING !!!!!")
            return
        elif debug > 0:
            print(f"~ Skipped creating nodes — using existing Principled BSDF: {shader.name}")

    # 📦 Helpers for Node Creation (Simplified: Only gets or creates)
    def add_tex(path, label, location, non_color=False):
        matches = [n for n in nodes if isinstance(n, bpy.types.ShaderNodeTexImage) and n.label == label]
        if not matches:
            img = bpy.data.images.load(path)
            node = nodes.new("ShaderNodeTexImage")
            node.image = img
            node.label = label
            node.location = location
            if non_color:
                node.image.colorspace_settings.name = 'Non-Color'
            return node
        
        # If duplicates exist, return the one that actually has output links
        matches.sort(key=lambda n: any(len(out.links) > 0 for out in n.outputs), reverse=True)
        return matches[0]

    def get_or_create_node(node_type, label, location):
        matches = [n for n in nodes if n.bl_idname == node_type and n.label == label]
        if not matches:
            node = nodes.new(node_type)
            node.label = label
            node.location = location
            return node
            
        matches.sort(key=lambda n: any(len(out.links) > 0 for out in n.outputs), reverse=True)
        return matches[0]

    # 🖼 Base Color
    tex_node = add_tex(base_color_path, "Base Color", (-600, 0))

    # 🧪 Mask Texture
    mask_node = add_tex(mask_path, "Mask Texture", (-600, -300), non_color=True)
    
    # 🧪 Separate RGB Node
    sep_node = get_or_create_node("ShaderNodeSeparateRGB", "Mask Separator", (-300, -200))
    links.new(mask_node.outputs['Color'], sep_node.inputs['Image'])

    # 🧪 AO from Green → multiply into Base Color
    mix_node = get_or_create_node("ShaderNodeMixRGB", "AO Multiply", (-300, 0))
    mix_node.blend_type = 'MULTIPLY'
    
    links.new(tex_node.outputs['Color'], mix_node.inputs['Color1'])     # Base Color
    links.new(sep_node.outputs['G'], mix_node.inputs['Color2'])         # AO
    links.new(mix_node.outputs['Color'], shader.inputs['Base Color'])   # Result

    # 🧪 Metallic from Red
    links.new(sep_node.outputs['R'], shader.inputs['Metallic'])

    # 🧪 Roughness from Blue
    links.new(sep_node.outputs['B'], shader.inputs['Roughness'])

    # 🧹 Garbage Collection: Prune Dead Overlapping Branches
    # Runs continuously until a full pass completes with 0 deletions
    pruning = True
    while pruning:
        pruning = False
        # Wrap in list() to safely iterate while deleting
        for n in list(nodes): 
            if n.bl_idname in ["ShaderNodeBsdfPrincipled", "ShaderNodeOutputMaterial"]:
                continue
            
            has_outputs = any(len(out.links) > 0 for out in n.outputs)
            
            if not has_outputs:
                # Is there a node of the exact same type right underneath it?
                is_overlapping = any(other != n and other.bl_idname == n.bl_idname and other.location == n.location for other in nodes)
                
                if is_overlapping:
                    deleted_name = n.label or n.name
                    nodes.remove(n)
                    pruning = True  # We deleted something! Run the loop again to catch new dead branches.
                    if debug > 0:
                        print(f"- GC Pruned dead overlapping node: '{deleted_name}'")

    # 🧱 Assign material to selected faces
    if selected_faces is not None:
        if debug > 0:
            print(f"> Assigning material to selected faces in {mesh_object.name}...")
            
        if mat.name not in [m.name for m in mesh_object.data.materials]:
            mesh_object.data.materials.append(mat)

        slot_index = mesh_object.data.materials.find(mat.name)

        bpy.context.view_layer.objects.active = mesh_object
        bpy.ops.object.mode_set(mode='OBJECT')

        for face in mesh_object.data.polygons:
            face.select = (face.index in selected_faces)
            if face.select:
                face.material_index = slot_index

        if debug > 0:
            print(f"+ Assigned geometry to material slot {slot_index} ({material_name})")
    else:
        slot_index = mesh_object.data.materials.find(mat.name)
        if slot_index != -1:
            assigned_faces = [f for f in mesh_object.data.polygons if f.material_index == slot_index]
            if assigned_faces:
                print(f"> Skip assigning — material already applied to {len(assigned_faces)} faces")
            else:
                print(f"! Warning: No selected faces and no existing assignments for material '{material_name}'")

        bpy.context.view_layer.objects.active = mesh_object
        bpy.ops.object.mode_set(mode='OBJECT')









def select_uv_by_area(mesh_object, uv_x_cond, uv_y_cond):
    print(f"~\t    select_uv_by_area started")
    bpy.context.view_layer.objects.active = mesh_object
    bpy.ops.object.mode_set(mode='EDIT')
    bm = bmesh.from_edit_mesh(mesh_object.data)
    uv_layer = bm.loops.layers.uv.verify()

    matching_faces = set()
    for face in bm.faces:
        if all(uv_x_cond(loop[uv_layer].uv.x) and uv_y_cond(loop[uv_layer].uv.y) for loop in face.loops):
            matching_faces.add(face.index)

    bpy.ops.object.mode_set(mode='OBJECT')
    return matching_faces

def create_body_texture_and_uv( img, mask_img, mesh_object, output_bc_path, output_m_path, debug=0, body_split_x=614, overwrite_existing_textures=True, debug_dir=None ):
    import bpy, bmesh
    from PIL import Image
    from pathlib import Path
    from mathutils import Vector
    print(f">\t create_body_texture_and_uv started")
    canvas_size = 1024

    # 🧹 Delete existing textures if needed
    if overwrite_existing_textures:
        for path_str in [output_bc_path, output_m_path]:
            path = Path(path_str)
            if path.exists():
                path.unlink()
                if debug > 0:
                    print(f"! Overwrote existing texture: {path.name}")

    # 🎯 Grab top-left pixel color
    top_left_color = img.getpixel((0, 0))

    # 🖼 Generate base color texture
    body_texture = Image.new("RGBA", (canvas_size, canvas_size), top_left_color)
    body_texture.paste(img.crop((0, 0, body_split_x, canvas_size)), (0, 0))
    body_texture.save(output_bc_path)

    # 🖼 Generate mask texture
    body_mask = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    body_mask.paste(mask_img.crop((0, 0, body_split_x, canvas_size)), (0, 0))
    body_mask.save(output_m_path)

    if debug > 0:
        print(f"> Body split at x={body_split_x}px")
        print(f"> Canvas size: {canvas_size}x{canvas_size}")
        print(f"> Top-left pixel color used for fill: {top_left_color}")

    # 🎨 Create material and assign to geometry
    if mesh_object.data.materials:
        base_name = mesh_object.data.materials[0].name
    else:
        base_name = "BodyMat"
    material_name = base_name  # Reuse material slot name or fallback

    create_material_and_assign(
        mesh_object,
        material_name,
        output_bc_path,
        output_m_path,
        None,
        debug
    )

    # 📐 No UV transform needed
    bpy.context.view_layer.objects.active = mesh_object
    bpy.ops.object.mode_set(mode='EDIT')
    bm = bmesh.from_edit_mesh(mesh_object.data)
    uv_layer = bm.loops.layers.uv.verify()
    bmesh.update_edit_mesh(mesh_object.data)
    bpy.ops.object.mode_set(mode='OBJECT')
    print(f"? UVs unchanged for body material '{material_name}'")

    if debug > 0:
        if os.path.exists(output_bc_path):
            body_saved = Image.open(output_bc_path).convert("RGBA")
            draw = ImageDraw.Draw(body_saved)
            bpy.ops.object.mode_set(mode='EDIT')
            bm = bmesh.from_edit_mesh(mesh_object.data)
            uv_layer = bm.loops.layers.uv.verify()
            for face in bm.faces:
                coords = []
                for loop in face.loops:
                    uv = loop[uv_layer].uv
                    x = int(uv.x * canvas_size)
                    y = int((1 - uv.y) * canvas_size)
                    coords.append((x, y))
                if coords:
                    coords.append(coords[0])
                    draw.line(coords, fill=(0, 255, 0, 255), width=1)
            bpy.ops.object.mode_set(mode='OBJECT')
            debug_dir_for_save = debug_dir or os.path.dirname(output_bc_path)
            os.makedirs(debug_dir_for_save, exist_ok=True)
            debug_basename = os.path.splitext(os.path.basename(output_bc_path))[0]
            debug_path = os.path.join(debug_dir_for_save, f"{debug_basename}_debug_uv_overlay.png")
            body_saved.save(debug_path)
            print(f"+ UV debug image saved: {debug_path}") if debug > 0 else None

def create_eye_texture_and_uv(img, mask_img, mesh_object, output_bc_path, output_m_path, debug=0, debug_dir=None):
    print(f">\t create_eye_texture_and_uv started")
    if overwrite_existing_textures:
        for path in [output_bc_path, output_m_path]:
            if os.path.exists(path):
                os.remove(path)
                if debug > 0:
                    print(f"!\tDeleting existing texture file: {path}.")

    canvas_size = 1024
    scale_factor = eye_scale
    if mesh_object.data.materials:
        base_name = mesh_object.data.materials[0].name
    else:
        base_name = "BodyMat"
    material_name = base_name.replace("_Body", "_Eye")
    
    selected_faces = select_uv_by_area(
        mesh_object,
        lambda x: x >= body_split_x / 1024,
        lambda y: y >= eye_mouth_split_y / 1024
    )


    # 🖼 STEP 1: Crop & scale from top-right
    if enable_step1:
        # Step 1: Crop the eye region
        crop_box = (body_split_x, 0, canvas_size, eye_mouth_split_y)
        eye_crop = img.crop(crop_box)
        mask_crop = mask_img.crop(crop_box)

        if debug > 0:
            print(f"\n> Step 1: Get the eye from the base texture")
            print(f"    - Selecting area {crop_box}")
            print(f"    - Selection size: {eye_crop.size}")

        # Create blank canvas
        eye_canvas = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
        mask_canvas = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))

        # Paste cropped region in top-right corner
        paste_x = canvas_size - eye_crop.width
        paste_y = 0
        eye_canvas.paste(eye_crop, (paste_x, paste_y))
        mask_canvas.paste(mask_crop, (paste_x, paste_y))

        if debug > 0:
            print(f"    - Pasting eye and mask at ({paste_x}, {paste_y}) into blank image")

        # Scale entire canvas
        scaled_w = int(canvas_size * scale_factor)
        scaled_h = int(canvas_size * scale_factor)
        eye_scaled = eye_canvas.resize((scaled_w, scaled_h), Image.LANCZOS)
        mask_scaled = mask_canvas.resize((scaled_w, scaled_h), Image.LANCZOS)

        if debug > 0:
            print(f"    - Scaled canvas to: ({scaled_w}x{scaled_h})")
            print(f"    - Eye area width: {canvas_size - body_split_x} px")
            #~  print(f"> Step 1C: mask_scaled size: {mask_scaled.size}")

        # Translate back so top-right aligns
        correction_x = scaled_w - canvas_size
        correction_y = 0
        final_canvas = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
        final_mask = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
        final_canvas.paste(eye_scaled, (-correction_x, correction_y))
        final_mask.paste(mask_scaled, (-correction_x, correction_y))

        eye_img_scaled = final_canvas
        eye_mask_scaled = final_mask
        scaled_size = ( int((canvas_size - body_split_x) * scale_factor), canvas_size)

        if debug > 0:
            print(f"    - Final correction offset: (-{correction_x}px, {correction_y}px)")
            print(f"    - eye_img_scaled size: {scaled_size}")

    else:
        eye_img_scaled = img
        eye_mask_scaled = mask_img
        scaled_size = eye_img_scaled.size

        if debug > 0:
            print(f"> Step 1: Skipped. Using original image size: {scaled_size}")


    # 🪛 STEP 2: Adjust column spacing (centered)
    if enable_step2 and eye_h_adjust != 0:
        scaled_w, scaled_h = scaled_size
        right_x = canvas_size
        left_x = canvas_size - scaled_w
        mid_x = left_x + (scaled_w // 2)

        if debug > 0:
            print(f"\n> Step 2: add or remove {eye_h_adjust} px horizontal spacing between columns")
            print(f"    ~ Eye region boundry Left = {left_x}    Mid = {mid_x}    Right = {right_x}")

        # Crop columns from inside the scaled eye region
        left_col = eye_img_scaled.crop((left_x, 0, mid_x, canvas_size))
        right_col = eye_img_scaled.crop((mid_x, 0, right_x, canvas_size))
        left_col_mask = eye_mask_scaled.crop((left_x, 0, mid_x, canvas_size))
        right_col_mask = eye_mask_scaled.crop((mid_x, 0, right_x, canvas_size))

        if eye_h_adjust > 0:
            spacer = Image.new("RGBA", (eye_h_adjust, canvas_size), (0, 0, 0, 0))
            spacer_mask = Image.new("RGBA", (eye_h_adjust, canvas_size), (0, 0, 0, 0))
            adjusted_width = scaled_w + eye_h_adjust

            result = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
            result.paste(left_col, (left_x - eye_h_adjust, 0))
            result.paste(spacer, (mid_x - eye_h_adjust, 0))
            result.paste(right_col, (mid_x, 0))

            result_mask = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
            result_mask.paste(left_col_mask, (left_x - eye_h_adjust, 0))
            result_mask.paste(spacer_mask, (mid_x - eye_h_adjust, 0))
            result_mask.paste(right_col_mask, (mid_x, 0))

            if debug > 0:
                print(f"    ~ After adjusting Left = {left_x - eye_h_adjust}    Mid = {mid_x - eye_h_adjust}    Right = {right_x}")

            move_uv_x = -eye_h_adjust  # left section moves left
            eye_img_scaled = result
            eye_mask_scaled = result_mask
            scaled_size = (adjusted_width, scaled_h)

        elif eye_h_adjust < 0:
            shrink = abs(eye_h_adjust)
            left_trim = shrink // 2
            right_trim = shrink - left_trim

            new_left = left_col.crop((0, 0, left_col.width - left_trim, canvas_size))
            new_right = right_col.crop((right_trim, 0, right_col.width, canvas_size))
            new_left_mask = left_col_mask.crop((0, 0, left_col.width - left_trim, canvas_size))
            new_right_mask = right_col_mask.crop((right_trim, 0, right_col.width, canvas_size))

            adjusted_width = scaled_w - shrink

            result = Image.new("RGBA", (adjusted_width, scaled_h), (0, 0, 0, 0))
            result.paste(new_left, (left_x +  shrink, 0))  # moves right
            result.paste(new_right, (mid_x + right_trim, 0))

            result_mask = Image.new("RGBA", (adjusted_width, scaled_h), (0, 0, 0, 0))
            result_mask.paste(new_left_mask, (left_x +  shrink, 0))  # moves right
            result_mask.paste(new_right_mask, (mid_x + right_trim, 0))

            if debug > 0:
                print(f"    ~ After adjusting Left = {left_x - shrink}    Mid = {mid_x + right_trim}    Right = {right_x}")

            move_uv_x = -eye_h_adjust  # left section moves right
            eye_img_scaled = result
            eye_mask_scaled = result_mask
            scaled_size = (adjusted_width, scaled_h)
        
        move_uv_uv = (move_uv_x / canvas_size) * scale_factor

        if debug > 0:
            print(f"    ~ Adjusted eye texture width: {adjusted_width}px")
    else:
        move_uv_x = 0
        move_uv_uv = 0
        adjusted_width = scaled_size[0]
        if debug > 0:
            print("> Step 2: Skipped. No column spacing adjustment applied.")



    # 🧲 STEP 3: Center the adjusted eye texture horizontally
    if enable_step3:
        adjusted_width = scaled_size[0]
        offset_x = (canvas_size - adjusted_width) // 2
        offset_uv_x = (-offset_x / 2) / canvas_size
        
        eye_img_section = eye_img_scaled.crop((canvas_size - adjusted_width, 0, canvas_size, canvas_size))
        eye_img_section_mask = eye_mask_scaled.crop((canvas_size - adjusted_width, 0, canvas_size, canvas_size))

        # Center image
        centered_img = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
        centered_img.paste(eye_img_section, (offset_x, 0))

        centered_mask = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
        centered_mask.paste(eye_img_section_mask, (offset_x, 0))

        # Replace scaled images with centered versions
        eye_img_scaled = centered_img
        eye_mask_scaled = centered_mask

        if debug > 0:
            print(f"\n> Step 3: Centering adjusted eye section")
            print(f"    - Adjusted width: {adjusted_width}px")
            print(f"    - Target position Left: {offset_x}    Right: {offset_x + adjusted_width}")
            print(f"    - Calculated offset_x: {offset_x}px → offset_uv_x: {offset_uv_x:.4f} UV units")
    else:
        offset_x = 0
        offset_uv_x = 0
        if debug > 0:
            print("> Step 3: Skipped. No centering applied.")



    # 🖼 Output final texture and mask
    eye_img_scaled.save(output_bc_path)
    eye_mask_scaled.save(output_m_path)

    if debug > 0:
        print(f"\n? Texture saved to: {output_bc_path}")
        print(f"? Mask saved to: {output_m_path}")



    create_material_and_assign(
        mesh_object,
        material_name,
        output_bc_path,
        output_m_path,
        selected_faces,
        debug
    )

    first_logged = False
    
    # 📐 UV Transform (scaled from top-right)
    bpy.context.view_layer.objects.active = mesh_object
    bpy.ops.object.mode_set(mode='EDIT')
    bm = bmesh.from_edit_mesh(mesh_object.data)
    bm.faces.ensure_lookup_table()
    uv_layer = bm.loops.layers.uv.verify()

    for face_index in selected_faces:
        face = bm.faces[face_index]
        for loop in face.loops:
            original_uv = loop[uv_layer].uv.copy()
            uv = original_uv.copy()

            if enable_step1:
                uv = Vector((1.0, 1.0)) - (Vector((1.0, 1.0)) - uv) * scale_factor
                scaled_uv = uv.copy()
            else:
                scaled_uv = uv.copy()

            if enable_step2:
                uv.x += move_uv_uv
                adjusted_uv = uv.copy()
            else:
                adjusted_uv = uv.copy()

            loop[uv_layer].uv = uv

            if debug > 0 and not first_logged:
                print(f" UV Transform Trace [First Loop]:")
                print(f"    • Original UV:     ({original_uv.x:.4f}, {original_uv.y:.4f})")
                if enable_step1:
                    print(f"    • After Scale:     ({scaled_uv.x:.4f}, {scaled_uv.y:.4f})")
                else:
                    print(f"    • Scale Skipped")

                if enable_step2:
                    print(f"    • After Adjust:    ({adjusted_uv.x:.4f}, {adjusted_uv.y:.4f})")
                else:
                    print(f"    • Adjust Skipped")

                first_logged = True


    bmesh.update_edit_mesh(mesh_object.data)
    bpy.ops.object.mode_set(mode='OBJECT')
    print(f"? UVs transformed for eye material '{material_name}'")

    if debug > 0 and os.path.exists(output_bc_path):
        eye_saved = Image.open(output_bc_path).convert("RGBA")
        draw = ImageDraw.Draw(eye_saved)

        # Find the eye material slot index so we only draw its faces
        eye_mat_idx = None
        for i, mat in enumerate(mesh_object.data.materials):
            if mat and mat.name == material_name:
                eye_mat_idx = i
                break

        uv_draw_configs = [
            {"label": "x0% y0%",    "shift_x": 0.0,  "shift_y": 0.0,    "color": (255, 0, 0, 255)},
            {"label": "x50% y0%",   "shift_x": 0.5,  "shift_y": 0.0,    "color": (0, 0, 255, 255)},
            {"label": "x0% y-25%",  "shift_x": 0.0,  "shift_y": -0.25,  "color": (0, 255, 0, 255)},
            {"label": "x50% y-25%", "shift_x": 0.5,  "shift_y": -0.25,  "color": (255, 255, 0, 255)},
            {"label": "x0% y-50%",  "shift_x": 0.0,  "shift_y": -0.50,  "color": (255, 0, 255, 255)},
            {"label": "x50% y-50%", "shift_x": 0.5,  "shift_y": -0.50,  "color": (0, 255, 255, 255)},
            {"label": "x0% y-75%",  "shift_x": 0.0,  "shift_y": -0.75,  "color": (255, 165, 0, 255)},
            {"label": "x50% y-75%", "shift_x": 0.5,  "shift_y": -0.75,  "color": (128, 0, 128, 255)},
        ]

        bpy.ops.object.mode_set(mode='EDIT')
        bm = bmesh.from_edit_mesh(mesh_object.data)
        bm.faces.ensure_lookup_table()
        uv_layer = bm.loops.layers.uv.verify()

        for config in uv_draw_configs:
            for face in bm.faces:
                if eye_mat_idx is not None and face.material_index != eye_mat_idx:
                    continue
                coords = []
                for loop in face.loops:
                    uv = loop[uv_layer].uv
                    shifted_uv_x = uv.x + config['shift_x']
                    shifted_uv_y = uv.y + config['shift_y']
                    x = int(shifted_uv_x * canvas_size)
                    y = int((1 - shifted_uv_y) * canvas_size)
                    coords.append((x, y))
                if coords:
                    coords.append(coords[0])
                    draw.line(coords, fill=config['color'], width=1)

        bpy.ops.object.mode_set(mode='OBJECT')
        debug_dir_for_save = debug_dir or os.path.dirname(output_bc_path)
        os.makedirs(debug_dir_for_save, exist_ok=True)
        debug_basename = os.path.splitext(os.path.basename(output_bc_path))[0]
        debug_path = os.path.join(debug_dir_for_save, f"{debug_basename}_debug_uv_overlay.png")
        eye_saved.save(debug_path)
        print(f"+ UV debug image saved: {debug_path}") if debug > 0 else None

def create_mouth_texture_and_uv(base_img, mask_img, mesh_object, mouth_bc_path, mouth_m_path, debug = 0, debug_dir=None):
    print(f">\t create_mouth_texture_and_uv started")
    """
    Processes the mouth region of a texture, scales it with adjustments,
    saves new textures, and remaps UVs for the corresponding faces.
    """
    print(f"\n\n-{'='*150}\n-=\t\t==== CREATING MOUTH TEXTURE AND UVS ====\t\t\n-{'='*150}\n") if debug > 0 else None

    def _process_image(source_img, name_for_debug):
        print(f"\n--- Processing {name_for_debug} ---")
        
        # Step 1: Scale the entire image up
        scaled_size = (int(canvas_size * scale_factor), int(canvas_size * scale_factor))
        print(f"> Scaling {name_for_debug} from {source_img.size} to {scaled_size}...")
        scaled_img = source_img.resize(scaled_size, Image.Resampling.LANCZOS)

        # Step 2: Define the source region in the scaled image
        src_region_w = (canvas_size - body_split_x) * scale_factor
        src_region_h = (canvas_size - eye_mouth_split_y) * scale_factor
        
        # Center of the mouth source region in the *scaled* image
        src_center_x = (body_split_x * scale_factor) + (src_region_w / 2.0)
        src_center_y = (eye_mouth_split_y * scale_factor) + (src_region_h / 2.0)
        print(f"> Source mouth region center in scaled image: ({src_center_x:.2f}, {src_center_y:.2f})px")

        # --- Code to add for debugging center lines ---
        if debug > 0:
            try:
                # Create a copy of the scaled image to draw on without affecting the original
                debug_center_img = scaled_img.copy()
                draw = ImageDraw.Draw(debug_center_img)
                
                # Draw the vertical center line (X-axis)
                draw.line( [(src_center_x, 0), (src_center_x, scaled_size[1])], fill="red", width=3 )
                draw.line( [(src_center_x+(mouth_h_adjust / 2.0), 0), (src_center_x+(mouth_h_adjust / 2.0), scaled_size[1])], fill="red", width=3 ) if mouth_h_adjust < 0 else None
                draw.line( [(src_center_x-(mouth_h_adjust / 2.0), 0), (src_center_x-(mouth_h_adjust / 2.0), scaled_size[1])], fill="red", width=3 ) if mouth_h_adjust < 0 else None
                draw.line( [(src_center_x, 0), (src_center_x, scaled_size[1])], fill="red", width=3 ) if mouth_h_adjust < 0 else None
                # Draw the horizontal center line (Y-axis)
                draw.line( [(0, src_center_y), (scaled_size[0], src_center_y)], fill="red", width=3 )
                draw.line( [(0, src_center_y+(mouth_v_adjust)), (scaled_size[0], src_center_y+(mouth_v_adjust))], fill="red", width=3 ) if mouth_v_adjust < 0 else None
                draw.line( [(0, src_center_y-(mouth_v_adjust)), (scaled_size[0], src_center_y-(mouth_v_adjust))], fill="red", width=3 ) if mouth_v_adjust < 0 else None
                draw.line( [(0, src_center_y), (scaled_size[0], src_center_y)], fill="red", width=3 ) if mouth_v_adjust < 0 else None
                
                debug_dir_for_save = debug_dir or os.path.dirname(mouth_bc_path)
                os.makedirs(debug_dir_for_save, exist_ok=True)
                debug_filename = f"debug_{name_for_debug}_scaled_centers.png"
                debug_path = os.path.join(debug_dir_for_save, debug_filename)
                debug_center_img.save(debug_path)
                print(f"  ? Saved center lines debug image to: {debug_path}") if debug > 0 else None

            except Exception as e:
                print(f"  ! Could not save debug center lines image: {e}")
        # --- End of added code ---

        # Step 3: Create the new image by reassembling four quadrants
        # This process inserts the horizontal and vertical gaps/overlaps
        final_img = Image.new('RGBA', (canvas_size, canvas_size))
        half_canvas = canvas_size // 2
        
        print(f"> Assembling final {canvas_size}x{canvas_size} image with adjustments...") if debug > 0 else None
        print(f"> h_adjust: {mouth_h_adjust}px, v_adjust: {mouth_v_adjust}px") if debug > 0 else None

        # Define source and destination boxes for the 4 quadrants
        # Coords are (left, upper, right, lower)
        coords = [
            # Top-Left Quadrant
            {'dest': (0, 0), 'src_box': (
                int(src_center_x + (mouth_h_adjust / 2.0) - half_canvas),
                int(src_center_y + (mouth_v_adjust / 2.0) - half_canvas),
                int(src_center_x + (mouth_h_adjust / 2.0)),
                int(src_center_y + (mouth_v_adjust / 2.0))
            )},
            # Top-Right Quadrant
            {'dest': (half_canvas, 0), 'src_box': (
                int(src_center_x - (mouth_h_adjust / 2.0)),
                int(src_center_y + (mouth_v_adjust / 2.0) - half_canvas),
                int(src_center_x - (mouth_h_adjust / 2.0) + half_canvas),
                int(src_center_y + (mouth_v_adjust / 2.0))
            )},
            # Bottom-Left Quadrant
            {'dest': (0, half_canvas), 'src_box': (
                int(src_center_x + (mouth_h_adjust / 2.0) - half_canvas),
                int(src_center_y - (mouth_v_adjust / 2.0)),
                int(src_center_x + (mouth_h_adjust / 2.0)),
                int(src_center_y - (mouth_v_adjust / 2.0) + half_canvas)
            )},
            # Bottom-Right Quadrant
            {'dest': (half_canvas, half_canvas), 'src_box': (
                int(src_center_x - (mouth_h_adjust / 2.0)),
                int(src_center_y - (mouth_v_adjust / 2.0)),
                int(src_center_x - (mouth_h_adjust / 2.0) + half_canvas),
                int(src_center_y - (mouth_v_adjust / 2.0) + half_canvas)
            )}
        ]
        
        print(f"~ Horizontal bounds, left = {int(src_center_x - (mouth_h_adjust / 2.0) - half_canvas)}, center = {src_center_x}, right = {int(src_center_x + (mouth_h_adjust / 2.0) + half_canvas)}") if debug > 0 else None

        # Crop from scaled image and paste into the final image
        for i, c in enumerate(coords):
            # Apply the final translation to the destination coordinates
            dest_x = c['dest'][0] + mouth_h_translate
            dest_y = c['dest'][1] + mouth_v_translate
            
            if debug > 1:
                print(f"  - Q{i+1}: Pasting to ({dest_x},{dest_y}) from source box {c['src_box']}")
            
            cropped_part = scaled_img.crop(c['src_box'])
            final_img.paste(cropped_part, (dest_x, dest_y))



        # Step 4: Fill transparent pixels with sampled background color
        try:
            pixels = final_img.load()
            width, height = final_img.size
            bg_color = None

            # Find the first non-transparent pixel (alpha > 0)
            for y in range(height):
                for x in range(width):
                    r, g, b, a = pixels[x, y]
                    if a > 0:
                        bg_color = (r, g, b, 255)
                        print(f"> Sampled background color from ({x},{y}): {bg_color}")
                        break
                if bg_color:
                    break

            # If a color was found, fill all transparent pixels with it
            if bg_color:
                for y in range(height):
                    for x in range(width):
                        if pixels[x, y][3] == 0:
                            pixels[x, y] = bg_color
                print("✓ Transparent pixels filled with sampled background color.")
            else:
                print("! No non-transparent pixel found. Background fill skipped.")

        except Exception as e:
            print(f"! Error during background fill: {e}")
            traceback.print_exc()

            
        print(f"+ {name_for_debug} processing complete.") if debug > 0 else None
        return final_img

    # --- Main Execution ---
    canvas_size = 1024
    scale_factor = mouth_scale
    base_name = mesh_object.data.materials[0].name if mesh_object.data.materials else "Default"
    material_name = base_name.replace("_Body", "_Mouth")

    # Select faces in the mouth region of the UV map
    selected_faces = select_uv_by_area(
        mesh_object,
        lambda x: x >= body_split_x / canvas_size,
        # In UV space, Y=0 is the bottom, so we select below the split line
        lambda y: y <= eye_mouth_split_y / canvas_size
    )

    if not selected_faces:
        print("! No faces found in the specified mouth UV area. Skipping Mouth Texture!")
        return

    try:
        # Step 1 & 2: Process both base and mask images
        mouth_img = _process_image(base_img, "BaseColor Image")
        mouth_mask_img = _process_image(mask_img, "Mask Image")

        # Step 3: Save the newly created textures
        print("\n> Step 3: Save textures")
        os.makedirs(os.path.dirname(mouth_bc_path), exist_ok=True)
        os.makedirs(os.path.dirname(mouth_m_path), exist_ok=True)
        mouth_img.save(mouth_bc_path)
        mouth_mask_img.save(mouth_m_path)
        print(f"✓ Saved texture: {mouth_bc_path}") if debug > 0 else None
        print(f"✓ Saved mask:    {mouth_m_path}") if debug > 0 else None

        # Step 4: Create a new material and assign it to the selected faces
        print("\n> Step 4: Create and assign new material") if debug > 0 else None
        create_material_and_assign(
            mesh_object,
            material_name,
            mouth_bc_path,
            mouth_m_path,
            selected_faces,
            debug
        )

        # --- [REPLACE THIS BLOCK] ---
        print("\n> Step 5: Assign UVs to selected faces") if debug > 0 else None

        bpy.context.view_layer.objects.active = mesh_object
        bpy.ops.object.mode_set(mode='EDIT')
        bm = bmesh.from_edit_mesh(mesh_object.data)
        bm.faces.ensure_lookup_table()
        uv_layer = bm.loops.layers.uv.verify()

        # UV translation needed to compensate for the pixel adjustments in the image
        u_offset = mouth_h_adjust / canvas_size
        v_offset = mouth_v_adjust / canvas_size
        
        print(f"> UV Transform: Scaling by {scale_factor:.2f} from (1.0, 0.0), translating by ({u_offset:.4f}, {v_offset:.4f}) or in pixels, ({1024*u_offset:.4f}, {1024*v_offset:.4f})") if debug > 0 else None

        for face_index in selected_faces:
            face = bm.faces[face_index]
            for loop in face.loops:
                uv = loop[uv_layer].uv
                
                # 1. Scale UVs relative to the bottom-right corner (1.0, 0.0)
                uv.x = 1.0 + (uv.x - 1.0) * scale_factor
                uv.y = uv.y * scale_factor

                # 2. Apply the offset to counteract the image adjustments
                uv.x -= u_offset
                uv.y -= v_offset

        bmesh.update_edit_mesh(mesh_object.data)
        bpy.ops.object.mode_set(mode='OBJECT')
        print("✓ UV assignment complete") if debug > 0 else None
        bpy.ops.ed.undo_push(message="Create Mouth Texture and UVs") if debug > 0 else None
        # --- [END OF REPLACEMENT BLOCK] ---

        


        # Step 6: Save a debug image with the new UV layout overlay
        if debug > 0:
            print("\n> Step 6: Save debug UV overlay") if debug > 0 else None

            # Create a copy to draw on. We don't want to modify the original image.
            debug_overlay_img = mouth_img.copy()
            draw = ImageDraw.Draw(debug_overlay_img)

            # Define the UV shifts and corresponding line colors.
            # The shifts are in the 0-1 UV space, where 0.5 represents a 50% shift.
            # The starting UV follows the TOP LEFT texture. origin is bottom left in blender, meaning we subtract y or add x
            # The colors are RGBA tuples for the drawing lines.
            uv_draw_configs = [
                {"label": "x0% y0%",   "shift_x": 0.0, "shift_y": 0.0,   "color": (255, 0, 0, 255)},
                {"label": "x50% y0%",  "shift_x": 0.5, "shift_y": 0.0,   "color": (0, 0, 255, 255)},
                {"label": "x0% y-50%", "shift_x": 0.0, "shift_y": -0.50, "color": (0, 255, 0, 255)},
                {"label": "x50% y-50%","shift_x": 0.5, "shift_y": -0.50, "color": (255, 255, 0, 255)},
            ]

            # Loop through each configuration to draw the different UV layouts.
            for config in uv_draw_configs:
                print(f"  - Drawing {config['label']}...") if debug > 0 else None
                
                # Since we just remapped the UVs to the 0-1 range, we can draw them directly.
                # We will apply the shift to these coordinates for drawing purposes.
                for face_index in selected_faces:
                    poly = mesh_object.data.polygons[face_index]
                    coords = []
                    for loop_index in poly.loop_indices:
                        # We must re-access the mesh data to get the updated UVs.
                        uv = mesh_object.data.uv_layers.active.data[loop_index].uv
                        
                        # Apply the shift to the UV coordinates for this specific drawing pass.
                        # NOTE: This does NOT modify the actual UV data in Blender.
                        shifted_uv_x = uv.x + config['shift_x']
                        shifted_uv_y = uv.y + config['shift_y']

                        # Convert the shifted UVs to pixel coordinates for drawing.
                        # PIL's Y-axis is top-down, so we use `(1 - y)`.
                        x = int(shifted_uv_x * canvas_size)
                        y = int((1 - shifted_uv_y) * canvas_size)
                        coords.append((x, y))

                    if coords:
                        coords.append(coords[0])  # Close the polygon by adding the first point again.
                        # Draw the line with the configured color and a fixed width.
                        draw.line(coords, fill=config['color'], width=1)
                        
            debug_dir_for_save = debug_dir or os.path.dirname(mouth_bc_path)
            os.makedirs(debug_dir_for_save, exist_ok=True)
            debug_basename = os.path.splitext(os.path.basename(mouth_bc_path))[0]
            debug_path = os.path.join(debug_dir_for_save, f"{debug_basename}_debug_uv_overlay.png")
            debug_overlay_img.save(debug_path)
            print(f"+ UV debug image saved: {debug_path}") if debug > 0 else None




    except Exception as e:
        print(f"\n! ERROR during texture/UV creation: {e}")
        import traceback
        traceback.print_exc()
    finally:
        # Ensure we exit edit mode if an error occurs
        if mesh_object.mode == 'EDIT':
            bpy.ops.object.mode_set(mode='OBJECT')
        print(f"\n+{'='*150}\n+=\t\t==== MOUTH TEXTURE AND UV SCRIPT COMPLETE ====\t\t+\n+{'='*150}\n") if debug > 0 else None






def main(base_folder):
    """
    The main function now simply builds the job queue and then starts the workflow.
    """
    print("--- Building job queue ---")
    
    global job_queue
    job_queue = []
    template_path = os.path.join(base_folder, 'maribo_template.blend')

    for maribo_folder_name in os.listdir(base_folder):
        if maribo_filter and maribo_folder_name not in maribo_filter:
            continue
        maribo_path = os.path.join(base_folder, maribo_folder_name)
        maribo_mesh_path = os.path.join(maribo_path, 'mesh')

        
        if not os.path.isdir(maribo_mesh_path):
            #~  print(f"- Not a folder: {maribo_folder_name} - Skipping!")
            continue

        # Fix typo: if "textuers" exists, rename to "textures"
        typo_folder = os.path.join(maribo_path, "textuers")
        correct_folder = os.path.join(maribo_path, "textures")
        if os.path.isdir(typo_folder) and not os.path.isdir(correct_folder):
            try:
                os.rename(typo_folder, correct_folder)
                print(f"- Renamed 'textuers' to 'textures' in {maribo_folder_name}")
            except Exception as e:
                print(f"! Failed to rename 'textuers' to 'textures' in {maribo_folder_name}: {e}")

        if not all(os.path.isdir(os.path.join(maribo_path, folder)) for folder in ["textures", "materials"]):
            print(f"- No texture or material folder in {maribo_folder_name} - Skipping!")
            continue

        for maribo_mesh in os.listdir(maribo_mesh_path):
            if not maribo_mesh.lower().endswith('.psk'):
                continue
            
            maribo_name = os.path.splitext(os.path.basename(maribo_mesh))[0]
            output_dir = os.path.join(maribo_path, "output")
            blend_path = os.path.join(output_dir, f"{maribo_name}.blend")
            
            if os.path.exists(blend_path):
                #~  print(f"+ Found existing output blend file: {maribo_name}.blend - Adding to queue.")
                # We use the existing blend file as the template, and don't save a new template
                job_queue.append({ 'maribo_path': maribo_path, 'maribo_name': maribo_name, 'blend_path': blend_path, 'save_template': False })
            else:
                print(f"+ Found PSK file for processing: {maribo_mesh} - Adding to queue.")
                # We use the master template file, and save it as a new template if necessary
                job_queue.append({ 'maribo_path': maribo_path, 'maribo_name': maribo_name, 'blend_path': template_path, 'save_template': not os.path.exists(template_path) })
    
    print(f"\n>{'='*150}\n>\t\tJob queue built with {len(job_queue)} tasks. Starting workflow.\n>{'='*150}\n")
    # This initial call will start the chain reaction.
    schedule_next_job()



def reset_scene_and_call_callback(callback, *args, file_path, save_template):
    """
    Clears the current Blender scene and registers a timer to call a callback function
    once the scene is ready (GUI mode) or calls it directly (headless mode).
    
    The file_path parameter determines if we load a pre-existing scene or start empty.
    The save_template parameter is a flag to determine if the loaded/empty scene
    should be saved as a new template.
    """
    
    # Check if we should load an existing file (either a processed blend or a template)
    if os.path.exists(file_path) and file_path.endswith('.blend'):
        print(f"~ Opening existing file: {file_path}")
        bpy.ops.wm.open_mainfile(filepath=file_path)
    else:
        # If the file doesn't exist, we start with an empty scene.
        bpy.ops.wm.read_homefile(use_empty=True)

    if HEADLESS:
        if save_template:
            os.makedirs(os.path.dirname(file_path), exist_ok=True)
            bpy.ops.wm.save_as_mainfile(filepath=file_path, relative_remap=True)
            print("+ Template file saved.")
        try:
            callback(*args)
        except Exception as e:
            import traceback
            print(f"! An error occurred during job execution: {e}")
            traceback.print_exc()
        finally:
            schedule_next_job()
        return
    
    def wait_for_scene_ready():
        if bpy.context.screen is None:
            print("~ Waiting for screen context...")
            return 0.5
        else:
            if save_template:
                print(f"\n! First run detected: Setting up viewport and saving template to '{file_path}'")
                for area in bpy.context.window.screen.areas:
                    for space in area.spaces:
                        if hasattr(space, 'clip_end'):
                            space.clip_end = 10000
                        if hasattr(space, 'shading'):
                            space.shading.type = 'MATERIAL'

                os.makedirs(os.path.dirname(file_path), exist_ok=True)
                bpy.ops.wm.save_as_mainfile(filepath=file_path, relative_remap=True)
                print("+ Template file saved.")

            try:
                # When the scene is ready, call the provided callback with its arguments.
                callback(*args)
            except Exception as e:
                # Catch any error and print a detailed traceback.
                import traceback
                print(f"! An error occurred during job execution: {e}")
                traceback.print_exc()
                return None
            finally:
                # This will always execute, regardless of success or failure of the callback.
                # The timer will re-register the scheduler to start the next job.
                if "aurail" in str(file_path).lower():
                    return None
                schedule_next_job() # TODO: Re-Enable this line!!!
                pass

            # The timer must return None to stop itself after the first execution.
            return None

    bpy.app.timers.register(wait_for_scene_ready)



def schedule_next_job():
    """
    Schedules the next job in the queue to be processed by registering a timer.
    """
    if not job_queue:
        print("\n=== All maribo jobs complete. Exiting. ===")
        return None  # Return None to unregister the timer

    # Pop the first job from the queue
    job = job_queue.pop(0)
    print(f"\n--- Starting next job ({len(job_queue)} remaining): {job['maribo_name']} ---")
    
    # Unpack job details
    maribo_path = job['maribo_path']
    maribo_name = job['maribo_name']
    blend_path = job['blend_path']
    save_template = job['save_template']
    
    # Kick off the asynchronous process for this single job.
    reset_scene_and_call_callback(process_maribo, maribo_path, maribo_name, file_path=blend_path, save_template=save_template)
    
    return 0.1 # Return a value to re-register this function as a timer



def import_psk_scaled(filepath, scale=0.01):
    bpy.ops.import_scene.psk(filepath=filepath)
    for obj in bpy.context.selected_objects:
        obj.scale *= scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)



def process_maribo(maribo_path, maribo_name):
    """
    The main processing function for a single maribo. This is called after
    the Blender scene has been reset.
    """
    # Switch to edit mode to set select mode safely
    screen = bpy.context.screen

    print(f"\n> Processing maribo {maribo_name} in folder: \"{maribo_path}\"")

    textures_path = os.path.join(maribo_path, "textures")
    output_dir = os.path.join(maribo_path, "output")
    debug_dir = os.path.join(maribo_path, "debug")
    output_thumbnail = f"T_{maribo_name}_icon_normal.png"

    os.makedirs(output_dir, exist_ok=True)
    os.makedirs(debug_dir, exist_ok=True)

    psk_path = os.path.join(maribo_path, "mesh", maribo_name+".psk")
    output_fbx = os.path.join(output_dir, f"{maribo_name}_Output.fbx")
    blend_path = os.path.join(output_dir, f"{maribo_name}.blend")

    # Flags to control skipping steps. Set true once I know a step _actually works_
    output_textures_correct = True
    output_uv_correct = False
    output_blend_correct = False
    output_fbx_correct = True
    output_thumb_correct = False

    if not os.path.exists(psk_path):
        print(f"-   \tMissing PSK for import: \"{psk_path}\"")
        return
    
    # If either the flag says our code doesn't work or the output files are missing, we need to reimport the PSK
    if force_mode or not os.path.exists(blend_path) or not output_blend_correct:
        print(f"~   \tImporting PSK: \"{psk_path}\"")

        # Check for existing armature and delete it with children
        existing_armature = next((obj for obj in bpy.data.objects if obj.type == 'ARMATURE'), None)
        if existing_armature:
            #~  print(f"! Existing armature found: {existing_armature.name} — deleting it and its children")
            bpy.ops.object.select_all(action='DESELECT')
            existing_armature.select_set(True)

            # Select all children of the armature
            for child in existing_armature.children:
                child.select_set(True)

            bpy.ops.object.delete()
            print("? Deleted existing armature and its children")

        # Import new PSK with scale
        import_psk_scaled(filepath=psk_path, scale=0.01)
        print(f"+\tSuccessfully imported PSK: {maribo_name}.psk")

        # Rename the new armature
        for obj in bpy.data.objects:
            try:
                if obj.type == 'ARMATURE':
                    obj.name = "Armature"
                    print("? Armature renamed")
                    break
            except Exception as e:
                print(f"! Error accessing object: {e}")


        # At this point, the file was either opened from the saved output blend or loaded from the template empty blend and imported - mesh should exist!!!
        mesh_object = next((obj for obj in bpy.context.scene.objects if obj.type == 'MESH'), None)
        if not mesh_object:
            print("! No mesh object found — aborting!!")
            return

        bpy.context.view_layer.objects.active = mesh_object
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.context.tool_settings.mesh_select_mode = (True, False, False)  # Face select
        bpy.ops.mesh.select_all(action='DESELECT')
        bpy.ops.mesh.select_non_manifold()
        bpy.ops.mesh.remove_doubles(threshold=0.00001)
        bpy.context.tool_settings.mesh_select_mode = (False, False, True)  # Face select
        bpy.ops.object.mode_set(mode='OBJECT')
        print("? Merged non-manifold vertices by distance 0.00001")
    
        # Save blend file
        bpy.ops.wm.save_as_mainfile(filepath=blend_path)
        print(f"+ Saved blend file: {blend_path}")
    
    else: # If it's not a new file, we still need to ensure there's a mesh
        mesh_object = next((obj for obj in bpy.context.scene.objects if obj.type == 'MESH'), None)
        if not mesh_object:
            print("! No mesh object found — aborting!!")
            return


    base_path = next((os.path.join(textures_path, f) for f in os.listdir(textures_path) if f.endswith("_BC.png") and maribo_name.lower() in f.lower()), None)
    mask_path = next((os.path.join(textures_path, f) for f in os.listdir(textures_path) if f.endswith("_M.png") and maribo_name.lower() in f.lower()), None)
    if not base_path or not mask_path:
        print("! Required source textures missing — aborting!!")
        return

    body_bc = os.path.join(output_dir, f"{maribo_name}_Split_BC.png")
    body_m = os.path.join(output_dir, f"{maribo_name}_Split_M.png")
    eye_bc = os.path.join(output_dir, f"{maribo_name}_Eye_BC.png")
    eye_m = os.path.join(output_dir, f"{maribo_name}_Eye_M.png")
    mouth_bc = os.path.join(output_dir, f"{maribo_name}_Mouth_BC.png")
    mouth_m = os.path.join(output_dir, f"{maribo_name}_Mouth_M.png")

    if test_mode:
        print(f"\n{'='*150}\n> TEST MODE: Rendering BEFORE split for {maribo_name}\n{'='*150}")
        before_path = os.path.join(debug_dir, f"TEST_{maribo_name}_BEFORE.png")
        saved_materials = list(mesh_object.data.materials)
        orig_mat_name = f"{maribo_name}_Original"
        mesh_object.data.materials.clear()
        create_material_and_assign(mesh_object, orig_mat_name, base_path, mask_path, None, debug=debug_level)
        orig_mat = bpy.data.materials.get(orig_mat_name)
        if orig_mat:
            mesh_object.data.materials.clear()
            mesh_object.data.materials.append(orig_mat)
            for face in mesh_object.data.polygons:
                face.material_index = 0
        render_head_view(debug_dir, os.path.basename(before_path))  # FIRST SCREENSHOT — BEFORE material splitting / UV moving / texture scaling
        mesh_object.data.materials.clear()
        for mat in saved_materials:
            mesh_object.data.materials.append(mat)

    if force_mode or not output_blend_correct or not output_textures_correct or not output_uv_correct or os.path.exists(body_bc) or not os.path.exists(body_m) or not os.path.exists(eye_bc) or not os.path.exists(eye_m) or not os.path.exists(mouth_bc) or not os.path.exists(mouth_m):
        try:
            with Image.open(base_path) as base_img, Image.open(mask_path) as mask_img:
                if base_img.size != (1024, 1024) or mask_img.size != (1024, 1024):
                    print(f"! Skipping: texture or mask not 1024x1024")
                    return
                
                print(f"\n\nProcessing body texture for {maribo_name}")
                create_body_texture_and_uv(base_img, mask_img, mesh_object, body_bc, body_m, debug=debug_level, debug_dir=debug_dir)   # <-- material splitting, UV moving, texture scaling happens here
                print(f"\n\nProcessing eye texture and UVs for {maribo_name}")
                create_eye_texture_and_uv(base_img, mask_img, mesh_object, eye_bc, eye_m, debug=debug_level, debug_dir=debug_dir)
                print(f"\n\nProcessing mouth texture and UVs for {maribo_name}")
                create_mouth_texture_and_uv(base_img, mask_img, mesh_object, mouth_bc, mouth_m, debug=debug_level, debug_dir=debug_dir)

        except Exception as e:
            print(f"! Error during texture/UV creation: {e}")
            raise e

    if test_mode:
        print(f"\n{'='*150}\n> TEST MODE: Rendering AFTER split for {maribo_name}\n{'='*150}")
        after_path = os.path.join(debug_dir, f"TEST_{maribo_name}_AFTER.png")
        render_head_view(debug_dir, os.path.basename(after_path))  # SECOND SCREENSHOT — AFTER material splitting / UV moving / texture scaling
        delta_path = os.path.join(debug_dir, f"TEST_{maribo_name}_DELTA.png")
        try:
            from PIL import ImageChops
            before_img = Image.open(before_path).convert('RGBA')
            after_img = Image.open(after_path).convert('RGBA')
            delta_img = ImageChops.difference(before_img, after_img)
            delta_img.save(delta_path)
            print(f"+ Saved delta image: {delta_path}")
        except Exception as e:
            print(f"! Failed to generate delta image: {e}")

    # Ensure auto-pack is enabled for .blend saves
    if not bpy.data.use_autopack:
        bpy.data.use_autopack = True
        print("+ Enabled 'Automatically Pack Resources' for .blend saves")

    # Export FBX with embed_textures (if supported)
    if force_mode or not output_fbx_correct or not os.path.exists(output_fbx):
        # Select mesh and armature
        bpy.ops.object.select_all(action='DESELECT')
        for obj in bpy.data.objects:
            if obj.type in ['ARMATURE', 'MESH']:
                obj.select_set(True)
                bpy.context.view_layer.objects.active = obj
        print("? Selected mesh and armature")

        # Export FBX with embed_textures flag
        try:
            bpy.ops.export_scene.fbx(
                filepath=output_fbx,
                use_selection=True,
                embed_textures=True  # Will be ignored if unsupported
            )
            print(f"+ Exported FBX to: {output_fbx} (embed_textures attempted)")
        except Exception as e:
            print(f"! FBX export failed: {e}")

    # Render thumbnail if needed
    if force_mode or not output_thumb_correct or not os.path.exists(os.path.join(output_dir, output_thumbnail)):
        position_head_view()
        render_head_view(output_dir, output_thumbnail)

    # Save .blend file with packed resources
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    print(f"+ Saved blend file: {blend_path}")




def position_head_view():
    """
    Automates the process of positioning the 3D viewport camera to get a
    consistent view of a model's head.

    This script assumes the scene contains an armature object with a bone
    named "head" and a corresponding mesh object.
    """
    if HEADLESS:
        return
    print(f"\n\n\n>{'='*150}\n>\tStarting automated camera positioning script...\n>{'='*150}")
    
    
    # Set a base distance and a multiplier to control the final zoom.
    base_distance = 0.5
    zoom_multiplier = 1.5

    # Define the desired pitch and yaw in degrees and convert to radians.
    yaw_angle = math.radians(125)
    pitch_angle = math.radians(90)
    
    # --------------------------------------------------------------------------
    # 1. Find and select the armature and mesh objects.
    # --------------------------------------------------------------------------
    armature_obj = None
    mesh_obj = None
    for obj in bpy.context.scene.objects:
        if obj.type == 'ARMATURE':
            armature_obj = obj
        if obj.type == 'MESH':
            mesh_obj = obj

    if not armature_obj:
        print("! ERROR: No armature object found in the scene.")
        return
    if not mesh_obj:
        print("! ERROR: No mesh object found in the scene.")
        return

    time.sleep(0.3)
    bpy.context.view_layer.objects.active = armature_obj
    bpy.ops.object.mode_set(mode='POSE')
    print("> Now in POSE mode.")
    
    for bone in armature_obj.pose.bones:
        bone.bone.select = True
    print("+ All bones in the armature are now selected.")
        
    # Find a 3D Viewport area to execute the operators in the correct context.
    area = next((a for a in bpy.context.screen.areas if a.type == 'VIEW_3D'), None)

    try:
        if not area:
            print("! ERROR: Could not find a 3D Viewport area to perform camera operations.")
            return

        time.sleep(0.1)
        
        # Use a context override to ensure the operators run in the 3D viewport.
        with bpy.context.temp_override(
            window=bpy.context.window,
            area=area,
            region=next(r for r in area.regions if r.type == 'WINDOW'),
            active_object=armature_obj,
            selected_objects=[armature_obj, mesh_obj]
        ):
            # Switch to Object mode so the viewport operators work correctly.
            bpy.ops.object.mode_set(mode='OBJECT')
            print("> Now in OBJECT mode.")
            time.sleep(0.1)
            
            rotation = Euler((pitch_angle, 0, yaw_angle), 'XYZ')
            
            region_3d = bpy.context.area.spaces.active.region_3d
            region_3d.view_rotation = rotation.to_quaternion()
            print(f"+ Camera pitch and yaw set to an absolute rotation {region_3d.view_rotation.angle}")
            time.sleep(0.1)

            # Deselect all objects and bones
            bpy.ops.object.select_all(action='DESELECT')
            for bone in armature_obj.pose.bones:
                bone.bone.select = False
            print("+ Deselected all bones and objects.")

            head_bone = armature_obj.pose.bones.get("head")
            if not head_bone:
                print("! WARNING: 'head' bone not found. Cannot set zoom.")
                return

            # --- Get the size of the head's bounding box ---
            head_pos, head_size, body_height = get_head_and_body_size(mesh_obj, armature_obj)

            # --- Dynamically set the camera distance and location ---
            new_distance = base_distance + (head_size * zoom_multiplier)
            
            # Optional vertical offset if model is short
            height_threshold = 1.2
            if head_pos.z < height_threshold:
                height_deficit = height_threshold - body_height
                vertical_offset = (height_deficit / 0.1) * 0.05
                print(f"~ Model is short. Applying upward camera offset: {vertical_offset:.4f}")
                region_3d.view_location.z += vertical_offset


            # Set the view location to the head bone's world space location.
            region_3d.view_location = head_bone.matrix.translation
            
            # Set the view distance (zoom level).
            region_3d.view_distance = new_distance
            bpy.ops.wm.redraw_timer(type='DRAW_WIN', iterations=1)
            print(f"+ Camera zoom set. New distance: {new_distance:.4f}")

    except Exception as e:
        print(f"! An error occurred: {e}")
        traceback.print_exc()
        print("\n")
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
        #~  print(f"\n\n{'='*150}\n\tScript finished.\n{'='*150}")





def get_model_dimensions(mesh_object):
    """
    Calculates the largest dimension of the provided mesh object's bounding box.

    Args:
        mesh_object (bpy.types.Object): The mesh object to measure.

    Returns:
        float: The largest dimension of the bounding box, or 1.0 if no mesh is found.
    """
    if not mesh_object or mesh_object.type != 'MESH':
        print("! ERROR: No valid mesh object provided to get dimensions. Defaulting to 1.0.")
        return 1.0  # Return a default scale
    
    # Calculate the bounding box and get the dimensions
    bbox_dimensions = mesh_object.dimensions
    
    # Return the largest dimension as a scaling factor
    return max(bbox_dimensions.x, bbox_dimensions.y, bbox_dimensions.z)


def get_head_and_body_size(mesh_obj, armature_obj):
    """
    Returns the world‐space head position, head length, and body height
    of the given armature.
    """
    head_bone = (armature_obj.pose.bones.get("head") 
                 or armature_obj.pose.bones.get("Head"))
    if not head_bone:
        print("! Head bone not found on armature:", armature_obj.name)
        return None, None, None
    
    # --- Get the size of the head's bounding box ---
    head_size = 0.0
    head_group = mesh_obj.vertex_groups.get(head_bone.name)
    head_group_index = -1
    if head_group:
        head_group_index = head_group.index

    if head_group_index != -1:
        min_coords = [float('inf')] * 3
        max_coords = [float('-inf')] * 3
        
        # Iterate over the mesh vertices to find those belonging to the head group.
        for vertex in mesh_obj.data.vertices:
            for group in vertex.groups:
                if group.group == head_group_index:
                    world_co = mesh_obj.matrix_world @ vertex.co
                    for i in range(3):
                        min_coords[i] = min(min_coords[i], world_co[i])
                        max_coords[i] = max(max_coords[i], world_co[i])
                    break

        # Calculate the size of the bounding box.
        head_bbox_size = Vector(max_coords) - Vector(min_coords)
        head_size = max(head_bbox_size)

    head_pos = armature_obj.matrix_world @ head_bone.head

    bbox_world = [
        armature_obj.matrix_world @ Vector(corner)
        for corner in armature_obj.bound_box
    ]
    z_vals = [v.z for v in bbox_world]
    body_height = max(z_vals) - min(z_vals)

    return head_pos, head_size, body_height



def render_head_view(output_dir, file_name):
    """
    Renders the current 3D viewport view to an image with a transparent background.
    Uses EEVEE engine and the EEVEE lighting rig based on head & body proportions.
    """
    print(">> Starting render process…")
    temp_objects = []

    # --------------------------------------------------------------------------
    # 1. Camera: reuse or create, then align with VIEW_3D
    # --------------------------------------------------------------------------
    cam_name = "TempCamera"
    cam_obj = bpy.data.objects.get(cam_name)
    if cam_obj and cam_obj.type == "CAMERA":
        cam_data = cam_obj.data
        print(f"? Using existing camera: {cam_name}")
    else:
        cam_data = bpy.data.cameras.new(cam_name)
        cam_obj = bpy.data.objects.new(cam_name, cam_data)
        bpy.context.scene.collection.objects.link(cam_obj)
        temp_objects.append(cam_obj)
        print(f"+ Created camera: {cam_name}")

    bpy.context.scene.camera = cam_obj

    if HEADLESS:
        yaw_angle = math.radians(125)
        pitch_angle = math.radians(35)
        base_distance = 0.5
        zoom_multiplier = 1.5

        armature = next((obj for obj in bpy.context.scene.objects if obj.type == 'ARMATURE'), None)
        mesh = next((obj for obj in bpy.context.scene.objects if obj.type == 'MESH'), None)

        if not armature:
            print("! ERROR: No armature object found in the scene.")
            return

        head_bone = (armature.pose.bones.get("head") or armature.pose.bones.get("Head"))
        if head_bone:
            target = head_bone.matrix.translation
            head_pos, head_size, body_height = get_head_and_body_size(mesh, armature) if mesh else (None, None, None)
            if head_size is None:
                head_size = 0.5
            distance = base_distance + head_size * zoom_multiplier

            height_threshold = 1.2
            if head_pos and head_pos.z < height_threshold and body_height:
                height_deficit = height_threshold - body_height
                vertical_offset = (height_deficit / 0.1) * 0.05
                target.z += vertical_offset
        else:
            target = Vector((0, 0, 0))
            distance = base_distance + 0.5 * zoom_multiplier

        cam_pos = target + distance * Vector((
            math.sin(yaw_angle) * math.cos(pitch_angle),
            math.cos(yaw_angle) * math.cos(pitch_angle),
            math.sin(pitch_angle)
        ))
        direction = (target - cam_pos).normalized()
        rot = direction.to_track_quat('-Z', 'Y')
        cam_obj.matrix_world = Matrix.Translation(cam_pos) @ rot.to_matrix().to_4x4()
        print("+ Aligned camera with target (headless mode).")
    else:
        area = next((a for a in bpy.context.screen.areas if a.type == "VIEW_3D"), None)
        if not area:
            print("! No 3D Viewport found; aborting.")
            return
        region_3d = area.spaces.active.region_3d
        cam_obj.matrix_world = region_3d.view_matrix.inverted()
        print("+ Aligned camera with viewport.")

    # --------------------------------------------------------------------------
    # 2. Proportions: detect head & body sizes
    # --------------------------------------------------------------------------
    armature = None
    mesh = None
    for obj in bpy.context.scene.objects:
        if obj.type == 'ARMATURE':
            armature = obj
        if obj.type == 'MESH':
            mesh = obj

    if not armature:
        print("! ERROR: No armature object found in the scene.")
        return
    if not mesh:
        print("! ERROR: No mesh object found in the scene.")
        return


    head_pos, head_size, body_height = get_head_and_body_size(mesh, armature)
    if head_pos is None:
        return

    print(f"Head Size: {head_size:.4f}   Body Height: {body_height:.4f}")
    reference = head_pos
    scale = body_height

    # --------------------------------------------------------------------------
    # 3. Lighting rig: recreate only the EEVEE lights from your offsets
    # --------------------------------------------------------------------------
    LIGHT_PRESETS = [
        {"name": "LeftSide",   "size":2.0,  "type": "AREA",  "offset": (-0.1439, -0.6199, -0.4692), "rotation": (-3.4142, 1.1826, -5.1338), "energy": 108.00, "cast_shadows": False},
        {"name": "RightSide",  "size":2.0,  "type": "AREA",  "offset": (-0.1105,  0.5539, -0.4823), "rotation": (-3.0103, 0.9525, -1.3310), "energy": 54.00, "cast_shadows": False},
        {"name": "KeyLight",   "size":1.5,  "type": "AREA",  "offset": ( 0.8462,  0.0394,  0.4714), "rotation": (0.0000,  1.0472,  0.0000), "energy": 60.00, "cast_shadows": False}
    ]

    # Remove any old or unused lights
    preset_names = {preset["name"] for preset in LIGHT_PRESETS}
    for obj in list(bpy.data.objects):  # Use list to avoid modifying during iteration
        if obj.type == "LIGHT" and obj.name not in preset_names:
            print(f"- Attempting to remove orphaned light: {obj.name}")
            try:
                # Unlink from all collections
                for coll in obj.users_collection:
                    try:
                        coll.objects.unlink(obj)
                    except Exception as e:
                        pass
                # Remove the object
                try:
                    bpy.data.objects.remove(obj)
                except Exception as e:
                    pass
                # Remove the light data if it still exists
                if obj.data and obj.data.users == 0:
                    try:
                        bpy.data.lights.remove(obj.data)
                    except Exception as e:
                        pass
            except Exception as e:
                pass
                #~  print(f"! Unexpected error while removing old light: {e}")


    # Create or update specified lights
    for preset in LIGHT_PRESETS:
        name = preset["name"]
        light_obj = bpy.data.objects.get(name)
        if light_obj and light_obj.type == "LIGHT":
            light_data = light_obj.data
            print(f"? Updating existing light: {name}")
        else:
            light_data = bpy.data.lights.new(name=name, type=preset["type"])
            light_obj = bpy.data.objects.new(name, light_data)
            bpy.context.scene.collection.objects.link(light_obj)
            print(f"+ Created light: {name}")

        light_obj.location = reference + Vector(preset["offset"]) * scale
        light_obj.rotation_mode = "XYZ"
        light_obj.rotation_euler = Euler(preset["rotation"], "XYZ")

        light_data.size = preset["size"] * scale
        light_data.energy = preset["energy"] * scale
        light_data.color = (1.0, 1.0, 1.0)
        light_data.use_shadow = preset["cast_shadows"]
        light_data.specular_factor = 1.0
        light_data.volume_factor   = 1.0
        light_data.shadow_soft_size = 0.0

    # --------------------------------------------------------------------------
    # 4. Render settings for EEVEE
    # --------------------------------------------------------------------------
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE_NEXT'
    scene.view_settings.view_transform = 'Khronos PBR Neutral'
    #~  scene.view_settings.look = 'None'  # Optional: disables contrast curve
    #~  scene.view_settings.exposure = 0.0
    #~  scene.view_settings.gamma = 1.0
    eevee = scene.eevee

    # shadow & volumetric settings
    eevee.shadow_pool_size          = '512'
    eevee.shadow_ray_count          = 1
    eevee.shadow_resolution_scale   = 1.0
    eevee.shadow_step_count         = 6
    eevee.use_shadow_jitter_viewport= False
    eevee.use_shadows               = True
    eevee.volumetric_shadow_samples = 16
    eevee.use_volumetric_shadows    = False

    scene.render.resolution_x       = 512
    scene.render.resolution_y       = 512
    scene.render.film_transparent   = True
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode  = 'RGBA'
    print("+ EEVEE engine and shadow settings configured.")

    os.makedirs(output_dir, exist_ok=True)
    bpy.context.scene.render.filepath = os.path.join(output_dir, file_name)


    # --------------------------------------------------------------------------
    # 5. Render & cleanup
    # --------------------------------------------------------------------------
    try:
        bpy.ops.render.render(write_still=True)
        print(f">> Render complete: {bpy.context.scene.render.filepath}")
    except Exception as e:
        print("! Render failed:", e)
        traceback.print_exc()
    finally:
        for obj in temp_objects:
            try:
                if obj.type == 'CAMERA':
                    bpy.data.cameras.remove(obj.data, do_unlink=True)
                elif obj.type == 'LIGHT':
                    bpy.data.lights.remove(obj.data, do_unlink=True)
                else:
                    bpy.context.scene.collection.objects.unlink(obj)
                    bpy.data.objects.remove(obj)
            except:
                pass
        bpy.context.scene.camera = None
        print("+ Cleaned up temporary objects.")
















def parse_script_args():
    global maribo_filter, test_mode, force_mode, debug_level
    argv = sys.argv
    script_args = argv[argv.index('--') + 1:] if '--' in argv else []

    base_folder = os.path.dirname(os.path.realpath(__file__))
    maribo_filter = []
    test_mode = False
    force_mode = False

    i = 0
    while i < len(script_args):
        if script_args[i] == '--test':
            test_mode = True
            debug_level = 2
        elif script_args[i] == '--force':
            force_mode = True
        elif script_args[i].startswith('-'):
            pass
        elif i == 0 and os.path.isdir(script_args[i]):
            base_folder = script_args[i]
        else:
            maribo_filter.append(script_args[i])
        i += 1

    return base_folder

def wait_for_blender_loaded():
    base_folder = parse_script_args()

    if test_mode:
        print(f"+ Test mode enabled for: {maribo_filter}")

    if maribo_filter:
        print(f"+ Filtering to maribos: {maribo_filter}")

    if HEADLESS:
        print(f"+ Base folder: {base_folder}")
        try:
            main(base_folder)
        except Exception as e:
            print(f"! Pipeline crashed: {e}")
            traceback.print_exc()
            sys.stdout.flush()
        return None

    if bpy.context.screen is None:
        print("~ UI not ready — deferring main execution")
        return 0.5
    print("+ UI context acquired — beginning main workflow")

    main(base_folder)
    return None


if HEADLESS:
    wait_for_blender_loaded()
else:
    bpy.app.timers.register(wait_for_blender_loaded)
