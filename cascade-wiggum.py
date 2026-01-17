#!/usr/bin/env python3
"""
cascade-wiggum initialization script
Sets up the configuration for the post_cascade_response hook
"""

import argparse
import json
import logging
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Dict, Any

from post_cascade_response import (
    activate_window,
    get_windsurf_window_for_pid,
    read_prompt_file,
    send_prompt_to_cascade,
)

logger = logging.getLogger(__name__)


def create_config(
    prompt_file: str,
    iterations: int,
    windsurf_pid: int,
    test_file: str | None,
    target_folder: str,
    startup_wait: float,
) -> Dict[str, Any]:
    """Create configuration dictionary"""
    return {
        "windsurf_pid": windsurf_pid,
        "target_folder": target_folder,
        "prompt_file": prompt_file,
        "max_iterations": iterations,
        "current_count": 0,
        "test_file": test_file,
        "startup_wait": startup_wait,
        "created_at": str(Path.cwd())
    }


def save_config(config: Dict[str, Any], config_path: Path) -> bool:
    """Save configuration to file"""
    try:
        with open(config_path, 'w') as f:
            json.dump(config, f, indent=2)
        return True
    except IOError as e:
        print(f"Error saving configuration: {e}", file=sys.stderr)
        return False


def ensure_hook_installed(hooks_path: Path, hook_command: str) -> bool:
    """Ensure post_cascade_response hook exists in the hooks file."""
    hooks_dir = hooks_path.parent
    hooks_dir.mkdir(parents=True, exist_ok=True)

    if hooks_path.exists():
        try:
            with open(hooks_path, 'r') as f:
                hooks_config = json.load(f)
        except (json.JSONDecodeError, IOError) as exc:
            print(f"Failed to read hooks file: {exc}", file=sys.stderr)
            return False
    else:
        hooks_config = {}

    hooks = hooks_config.setdefault("hooks", {})
    post_hooks = hooks.setdefault("post_cascade_response", [])

    if not isinstance(post_hooks, list):
        print("Invalid hooks format: post_cascade_response must be a list.", file=sys.stderr)
        return False

    if any(entry.get("command") == hook_command for entry in post_hooks if isinstance(entry, dict)):
        logger.info("Hook already installed in %s", hooks_path)
        return True

    post_hooks.append({"command": hook_command, "show_output": True})

    try:
        with open(hooks_path, 'w') as f:
            json.dump(hooks_config, f, indent=2)
        logger.info("Hook installed in %s", hooks_path)
        return True
    except IOError as exc:
        print(f"Failed to write hooks file: {exc}", file=sys.stderr)
        return False


def prepare_test_artifacts(target_folder: Path) -> tuple[Path, Path]:
    """Create a test prompt and expected output file paths."""
    prompt_path = target_folder / "cascade_wiggum_test_prompt.md"
    test_file = target_folder / "cascade_wiggum_test_output.txt"
    prompt_text = (
        "Create a file at the following path and write the word 'ok' inside it:\n"
        f"{test_file}\n"
        "Only reply once the file is created."
    )
    prompt_path.write_text(prompt_text)
    return prompt_path, test_file


def launch_windsurf(target_folder: Path) -> subprocess.Popen:
    """Launch Windsurf with the target folder."""
    logger.info("Launching Windsurf with folder %s", target_folder)
    return subprocess.Popen(["windsurf", str(target_folder)])


def wait_for_window(
    pid: int,
    target_folder: str,
    timeout_seconds: float = 30.0,
) -> int | None:
    """Wait for the Windsurf window to appear for the given pid."""
    logger.info("Waiting for Windsurf window for pid %s", pid)
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        window_id = get_windsurf_window_for_pid(pid, target_folder)
        if window_id:
            return window_id
        time.sleep(0.5)
    return None


def open_cascade() -> bool:
    """Open a new Cascade conversation."""
    try:
        logger.info("Opening Cascade conversation via Ctrl+Shift+L")
        subprocess.run(["xdotool", "key", "ctrl+shift+l"], check=True)
        time.sleep(0.5)
        logger.info("Opening Cascade via command palette")
        subprocess.run(["xdotool", "key", "ctrl+shift+p"], check=True)
        time.sleep(0.3)
        subprocess.run(
            ["xdotool", "type", "--delay", "50", "windsurf.openCascadeInNewGroup"],
            check=True,
        )
        time.sleep(0.1)
        subprocess.run(["xdotool", "key", "Return"], check=True)
        time.sleep(0.5)
        logger.info("Closing command palette")
        subprocess.run(["xdotool", "key", "Escape"], check=True)
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        logger.exception("Failed to open Cascade conversation")
        return False


def send_initial_prompt(config: Dict[str, Any], config_path: Path) -> bool:
    """Send the first prompt immediately after initialization."""
    logger.info("Preparing to send initial prompt")
    current_count = config.get("current_count", 0)
    max_iterations = config.get("max_iterations", 0)
    windsurf_pid = config.get("windsurf_pid")
    target_folder = config.get("target_folder")
    startup_wait = float(config.get("startup_wait", 0))

    if current_count >= max_iterations:
        logger.info("Initial prompt skipped: max iterations reached")
        print(
            f"Reached maximum iterations ({max_iterations}). Initial prompt skipped.",
            file=sys.stderr,
        )
        return True

    prompt_file = config.get("prompt_file")
    if not windsurf_pid or not prompt_file or not target_folder:
        logger.error("Missing windsurf pid, prompt file, or target folder in configuration")
        print(
            "Invalid configuration. windsurf_pid, target_folder, and prompt_file are required.",
            file=sys.stderr,
        )
        return False

    logger.info("Reading prompt file: %s", prompt_file)
    prompt = read_prompt_file(prompt_file)
    if not prompt:
        logger.error("Prompt file could not be read")
        print(f"Could not read prompt file: {prompt_file}", file=sys.stderr)
        return False

    logger.info("Searching for Windsurf window for pid: %s", windsurf_pid)
    window_id = wait_for_window(int(windsurf_pid), str(target_folder))
    if not window_id:
        logger.error("Windsurf window not found")
        print(f"Could not find Windsurf window for pid: {windsurf_pid}", file=sys.stderr)
        return False

    logger.info("Activating window id: %s", window_id)
    if not activate_window(window_id):
        logger.error("Failed to activate window")
        print(f"Could not activate window: {window_id}", file=sys.stderr)
        return False

    logger.info("Waiting for focus")
    time.sleep(0.5)
    if startup_wait > 0:
        logger.info("Waiting %ss for Windsurf startup", startup_wait)
        time.sleep(startup_wait)
    if not open_cascade():
        print("Failed to open Cascade conversation", file=sys.stderr)
        return False
    time.sleep(0.5)
    logger.info("Sending prompt to Cascade")
    if not send_prompt_to_cascade(prompt):
        logger.error("Failed to send prompt to Cascade")
        print("Failed to send prompt to Cascade", file=sys.stderr)
        return False

    config["current_count"] = current_count + 1
    if not save_config(config, config_path):
        logger.error("Failed to save updated iteration count")
        print("Failed to update iteration count", file=sys.stderr)
        return False

    logger.info(
        "Initial prompt sent (%s/%s)",
        current_count + 1,
        max_iterations,
    )
    print(
        f"Sent prompt to Cascade (iteration {current_count + 1}/{max_iterations})",
        file=sys.stderr,
    )
    return True


def check_dependencies() -> bool:
    """Check if required dependencies are installed"""
    import subprocess
    
    dependencies = ['wmctrl', 'xdotool', 'windsurf']
    missing = []
    
    for dep in dependencies:
        try:
            subprocess.run(['which', dep], check=True, capture_output=True)
        except subprocess.CalledProcessError:
            missing.append(dep)
    
    if missing:
        print(f"Missing required dependencies: {', '.join(missing)}", file=sys.stderr)
        print("Install them with: sudo apt-get install wmctrl xdotool", file=sys.stderr)
        return False
    
    return True


def main():
    """Main function"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
    )
    parser = argparse.ArgumentParser(
        description="Initialize cascade-wiggum hook configuration"
    )
    parser.add_argument(
        '--promptfile',
        required=False,
        help='Path to the file containing the prompt to send to Cascade'
    )
    parser.add_argument(
        '--iterations',
        type=int,
        default=10,
        help='Maximum number of iterations (default: 10)'
    )
    parser.add_argument(
        '--folder',
        required=True,
        help='Folder to open in Windsurf'
    )
    parser.add_argument(
        '--test-file',
        required=False,
        help='Optional file path to check for test success in the hook'
    )
    parser.add_argument(
        '--test',
        action='store_true',
        help='Generate a test prompt and temporary folder under the target folder'
    )
    parser.add_argument(
        '--startup-wait',
        type=float,
        default=45.0,
        help='Seconds to wait after window focus before opening Cascade (default: 45)'
    )
    
    args = parser.parse_args()
    
    # Check dependencies
    if not check_dependencies():
        sys.exit(1)
    
    if not args.promptfile and not args.test:
        print("--promptfile is required unless --test is provided.", file=sys.stderr)
        sys.exit(1)
    
    target_folder = Path(args.folder).expanduser().resolve()
    if not target_folder.exists():
        print(f"Folder not found: {target_folder}", file=sys.stderr)
        sys.exit(1)

    if args.test:
        target_folder = Path(tempfile.mkdtemp(prefix="cascade-wiggum-", dir=target_folder))
        logger.info("Created test folder at %s", target_folder)

    prompt_path = Path(args.promptfile).expanduser().resolve() if args.promptfile else None
    test_file_path: Path | None = None
    if args.test:
        prompt_path, test_file_path = prepare_test_artifacts(target_folder)
    elif prompt_path and not prompt_path.exists():
        print(f"Prompt file not found: {prompt_path}", file=sys.stderr)
        sys.exit(1)

    hooks_path = target_folder / ".windsurf" / "hooks.json"
    hook_command = str((Path(__file__).parent / "post_cascade_response.py").resolve())
    if not ensure_hook_installed(hooks_path, hook_command):
        sys.exit(1)

    windsurf_process = launch_windsurf(target_folder)
    logger.info("Launched Windsurf with pid %s", windsurf_process.pid)

    config = create_config(
        prompt_file=str(prompt_path),
        iterations=args.iterations,
        windsurf_pid=windsurf_process.pid,
        test_file=str(test_file_path or args.test_file) if (test_file_path or args.test_file) else None,
        target_folder=str(target_folder),
        startup_wait=args.startup_wait,
    )

    config_path = target_folder / ".cascade-wiggum.json"
    if save_config(config, config_path):
        print(f"Configuration saved to {config_path}")
        print(f"Windsurf pid: {windsurf_process.pid}")
        print(f"Prompt file: {prompt_path}")
        print(f"Max iterations: {args.iterations}")
        if test_file_path or args.test_file:
            print(f"Test file: {test_file_path or args.test_file}")
        if not send_initial_prompt(config, config_path):
            sys.exit(1)
    else:
        print("Failed to save configuration", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
