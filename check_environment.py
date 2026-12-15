from pathlib import Path
from runpy import run_path


if __name__ == "__main__":
    check_script = Path(__file__).resolve().parent / "python" / "check_environment.py"
    run_path(str(check_script), run_name="__main__")
