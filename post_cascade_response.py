#!/usr/bin/env python3
"""
post_cascade_response hook for Windsurf Cascade
Automatically sends prompts to Cascade after each response.
"""

import json
import logging
import os
import sys
import subprocess
import time
from pathlib import Path
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)


def load_config() -> Optional[Dict[str, Any]]:
    """Load configuration from .cascade-wiggum.json"""
    config_path = Path.cwd() / ".cascade-wiggum.json"

    logger.info("Loading configuration from %s", config_path)
    if not config_path.exists():
        logger.error("Configuration file not found")
        return None
    
    try:
        with open(config_path, 'r') as f:
            config = json.load(f)
        logger.info("Configuration loaded")
        return config
    except (json.JSONDecodeError, IOError):
        logger.exception("Failed to read configuration")
        return None


def save_config(config: Dict[str, Any]) -> bool:
    """Save configuration to .cascade-wiggum.json"""
    config_path = Path.cwd() / ".cascade-wiggum.json"

    try:
        with open(config_path, 'w') as f:
            json.dump(config, f, indent=2)
        logger.info("Configuration saved to %s", config_path)
        return True
    except IOError:
        logger.exception("Failed to save configuration")
        return False


def get_descendant_pids(root_pid: int) -> set[int]:
    """Return a set of descendant PIDs including the root."""
    try:
        result = subprocess.run(
            ["ps", "-eo", "pid,ppid"],
            capture_output=True,
            text=True,
            check=True,
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        logger.exception("Failed to list process tree")
        return {root_pid}

    children: dict[int, list[int]] = {}
    for line in result.stdout.splitlines()[1:]:
        parts = line.split()
        if len(parts) != 2:
            continue
        try:
            pid = int(parts[0])
            ppid = int(parts[1])
        except ValueError:
            continue
        children.setdefault(ppid, []).append(pid)

    discovered: set[int] = set()
    stack = [root_pid]
    while stack:
        pid = stack.pop()
        if pid in discovered:
            continue
        discovered.add(pid)
        stack.extend(children.get(pid, []))
    return discovered


def get_windsurf_window_for_pid(
    pid: int,
    target_folder: str | None = None,
) -> Optional[int]:
    """Get the window ID of the Windsurf window for a process ID"""
    try:
        process_ids = get_descendant_pids(pid)
        logger.info(
            "Listing windows via wmctrl for pid %s (tracked %s pids)",
            pid,
            len(process_ids),
        )
        result = subprocess.run(
            ['wmctrl', '-lp'],
            capture_output=True,
            text=True,
            check=True
        )

        preferred_matches: list[int] = []
        fallback_matches: list[int] = []
        title_matches: list[int] = []
        folder_name = Path(target_folder).name if target_folder else None
        for line in result.stdout.split('\n'):
            parts = line.split()
            if len(parts) < 3:
                continue
            window_id, _, window_pid = parts[:3]
            try:
                window_pid_int = int(window_pid)
            except ValueError:
                continue
            if window_pid_int in process_ids:
                parsed_id = int(window_id, 0)  # Handle hex (0x...) prefix
                logger.info(
                    "Matched window for pid %s (window pid %s) with id %s",
                    pid,
                    window_pid,
                    window_id,
                )
                if folder_name and folder_name in line:
                    preferred_matches.append(parsed_id)
                else:
                    fallback_matches.append(parsed_id)
            elif folder_name and folder_name in line:
                parsed_id = int(window_id, 0)
                title_matches.append(parsed_id)

        if preferred_matches:
            logger.info("Selected window matching folder name '%s'", folder_name)
            return preferred_matches[0]
        if fallback_matches:
            logger.info("Selected first matching window without folder filter")
            return fallback_matches[0]
        if title_matches:
            logger.warning(
                "Selected window by title match for '%s' without pid match",
                folder_name,
            )
            return title_matches[0]

        logger.warning("No matching window found for pid %s", pid)
        return None
    except (subprocess.CalledProcessError, FileNotFoundError):
        # wmctrl not installed or error occurred
        logger.exception("Failed to list windows with wmctrl")
        return None


def activate_window(window_id: int) -> bool:
    """Activate the specified window"""
    try:
        logger.info("Activating window %s", window_id)
        subprocess.run(
            ['wmctrl', '-ia', f'0x{window_id:x}'],
            check=True
        )
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        logger.exception("Failed to activate window %s", window_id)
        return False


def send_prompt_to_cascade(prompt: str) -> bool:
    """Send a prompt to Cascade, using Shift+Enter for line breaks."""
    try:
        logger.info("Typing prompt into Cascade")
        lines = prompt.splitlines()
        for index, line in enumerate(lines):
            if line:
                subprocess.run(
                    ['xdotool', 'type', '--delay', '50', line],
                    check=True,
                )
            if index < len(lines) - 1:
                subprocess.run(
                    ['xdotool', 'key', 'shift+Return'],
                    check=True,
                )

        time.sleep(0.1)

        logger.info("Submitting prompt with Return key")
        subprocess.run(
            ['xdotool', 'key', 'Return'],
            check=True,
        )

        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        logger.exception("Failed to send prompt to Cascade")
        return False


def read_prompt_file(prompt_file: str) -> Optional[str]:
    """Read the prompt from the specified file"""
    try:
        logger.info("Reading prompt file: %s", prompt_file)
        with open(prompt_file, 'r') as f:
            prompt = f.read().strip()
        if not prompt:
            logger.warning("Prompt file is empty: %s", prompt_file)
        return prompt
    except IOError:
        logger.exception("Failed to read prompt file: %s", prompt_file)
        return None


def main():
    """Main hook function"""
    log_file = os.path.expanduser("~/.ralph-cascade.log")
    logging.basicConfig(
        level=logging.INFO,
        filename=log_file,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )
    
    logging.info("Starting post_cascade_response hook")
    # Get the response from environment variable or stdin
    response = os.environ.get('CASCADE_RESPONSE')
    if not response:
        response = sys.stdin.read()
    logging.info("Received Cascade response (%s chars)", len(response))
    
    # Load configuration
    config = load_config()
    if not config:
        print("No .cascade-wiggum.json configuration found. Run 'cascade-wiggum init' first.", file=sys.stderr)
        sys.exit(1)
    
    # Check if we've reached max iterations
    current_count = config.get('current_count', 0)
    max_iterations = config.get('max_iterations', 10)
    logging.info("Iteration count: %s/%s", current_count, max_iterations)
    
    if current_count >= max_iterations:
        print(f"Reached maximum iterations ({max_iterations}). Hook disabled.", file=sys.stderr)
        sys.exit(0)
    
    # Get configuration values
    windsurf_pid = config.get('windsurf_pid')
    prompt_file = config.get('prompt_file')
    test_file = config.get('test_file')
    
    if not windsurf_pid or not prompt_file:
        print("Invalid configuration. windsurf_pid and prompt_file are required.", file=sys.stderr)
        sys.exit(1)

    if test_file:
        test_path = Path(test_file)
        if test_path.exists():
            logging.info("Test file detected at %s", test_path)
            config['current_count'] = max_iterations
            save_config(config)
            print(f"Test successful: {test_path} exists.", file=sys.stderr)
            sys.exit(0)
    
    # Read the prompt
    prompt = read_prompt_file(prompt_file)
    if not prompt:
        print(f"Could not read prompt file: {prompt_file}", file=sys.stderr)
        sys.exit(1)
    
    # Find the Windsurf window
    window_id = get_windsurf_window_for_pid(int(windsurf_pid))
    if not window_id:
        print(f"Could not find Windsurf window for pid: {windsurf_pid}", file=sys.stderr)
        sys.exit(1)
    
    # Activate the window
    if not activate_window(window_id):
        print(f"Could not activate window: {window_id}", file=sys.stderr)
        sys.exit(1)
    
    # Give the window time to focus
    time.sleep(0.5)
    
    # Send the prompt to Cascade
    if not send_prompt_to_cascade(prompt):
        print("Failed to send prompt to Cascade", file=sys.stderr)
        sys.exit(1)
    
    # Update the count
    config['current_count'] = current_count + 1
    save_config(config)
    logging.info("Prompt sent (%s/%s)", current_count + 1, max_iterations)
    
    print(f"Sent prompt to Cascade (iteration {current_count + 1}/{max_iterations})", file=sys.stderr)


if __name__ == "__main__":
    main()
