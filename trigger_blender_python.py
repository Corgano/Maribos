import subprocess
import os
import sys
import re
import builtins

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

# Path to Blender's Python executable
blender_python = r"C:\Program Files\Blender Foundation\Blender 4.3\4.3\python\bin\python.exe"

def ensure_blender_packages(packages):
    # Ensure pip is available
    #~  subprocess.run([blender_python, "-m", "ensurepip"])
    #~  subprocess.run([blender_python, "-m", "pip", "install", "--upgrade", "pip"])
    # Install each package
    for pkg in packages:
        print(f"Ensuring Blender Python has: {pkg}")
        subprocess.run([blender_python, "-m", "pip", "install", pkg])

# Path to Blender executable
blender_exe = r"C:\Program Files\Blender Foundation\Blender 4.3\blender.exe"
# Path to your Blender Python script
blender_script = os.path.join(os.path.dirname(__file__), "blender_convert.py")
# Path to your maribo base folder
maribo_base = r"C:\Modding\Palworld\Maribos"

headless = False
extra_args = []
maribo_names = []
for arg in sys.argv[1:]:
    if arg == '--headless':
        headless = True
    elif arg == '--test':
        headless = True
        extra_args.append('--test')
    elif arg == '--force':
        extra_args.append('--force')
    elif arg in ('--help', '-h'):
        print("Usage: python trigger_blender_python.py [options] [maribo_names...]")
        print("")
        print("Options:")
        print("  --headless       Run Blender in background (headless) mode")
        print("  --test           Run test mode (implies --headless, generates debug artifacts)")
        print("  --force          Force re-process all steps even if outputs exist")
        print("  --help, -h       Show this help message")
        print("")
        print("If maribo names are given, only those will be processed.")
        print("Otherwise all maribo folders are processed.")
        print("")
        print("Tip: Use 'python maribo_viewer.py' for the GUI.")
        sys.exit(0)
    else:
        extra_args.append(arg)
        maribo_names.append(arg)

cmd = [blender_exe]
if headless:
    cmd.append("--background")

required_packages = ["pillow"]
ensure_blender_packages(required_packages)

cmd.extend([
    "--python", blender_script,
    "--", maribo_base
] + extra_args)

print("Launching Blender with command:")
print(" ".join(f'"{c}"' if ' ' in c else c for c in cmd))

subprocess.run(cmd)