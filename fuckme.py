import bpy

# Make sure there's an object named "Cube"
cube = bpy.data.objects.get("Cube")
if cube:
    # Move the cube upward
    cube.location.z += 1.0

    # Scale the cube
    cube.scale = (1.5, 0.5, 0.5)

    # Rotate the cube slightly
    cube.rotation_euler.x += 0.2

    print("✅ Cube transformed successfully!")
else:
    print("❌ No object named 'Cube' was found.")
