# Ralph Cascade Wiggum Hook

A Windsurf Cascade post_cascade_response hook that automatically sends prompts to Cascade after each response.

## Features

- Launches Windsurf with a target folder and tracks the process ID
- Reads prompts from a file
- Limits the number of iterations
- Tracks progress in a configuration file
- Sends the first prompt immediately after initialization
- Installs the post_cascade_response hook in the target folder

## Setup

1. Install required dependencies:
```bash
sudo apt-get install wmctrl xdotool
```

2. Initialize the hook:
```bash
python3 cascade-wiggum.py --promptfile test_prompt.md --iterations 10 --folder /path/to/repo
```
This installs the hook in the target folder, launches Windsurf, sends the first prompt, and then the hook handles subsequent responses.

3. Enable the hook in Windsurf settings:
This is handled automatically by the initializer by editing `.windsurf/hooks.json` in the target folder. The entry looks like:
```json
{
  "hooks": {
    "post_cascade_response": [
      {
        "command": "/path/to/ralph-cascade/post_cascade_response.py",
        "show_output": true
      }
    ]
  }
}
```

## Usage

1. Create a prompt file (e.g., `prompt.md`) with the text you want to send to Cascade
2. Initialize the hook with the desired parameters
3. The hook will automatically send the prompt to Cascade after each response until the iteration limit is reached

To run a test that asks Cascade to create a file and verifies it in the hook:
```bash
python3 cascade-wiggum.py --test --iterations 2 --folder /tmp
```

## How It Works

1. `cascade-wiggum.py` writes `.cascade-wiggum.json` in the target folder.
2. It installs `post_cascade_response.py` in `.windsurf/hooks.json` for the target folder.
3. It launches Windsurf with the target folder and waits for the window to appear.
4. It opens a Cascade conversation and sends the first prompt.
5. The hook runs after each Cascade response, reads the prompt file, and sends the next prompt.

The hook only runs after a Cascade response is produced, so the first prompt must be sent
successfully for the automation loop to begin.

## Learnings

- Window focus and input timing are the most fragile parts of the flow. Prefer longer startup
  waits when Windsurf is cold-starting.
- PID matching can fail when Windsurf spawns child processes; window title fallback helps when
  the folder name is in the title.
- Sending the prompt depends on a focused Cascade input field, not just the main editor window.

## Best Practices

- Use `--startup-wait` to accommodate slow machine startups or heavy CPU load.
- Keep prompt files short and deterministic to reduce typing time and focus failures.
- Run the test mode (`--test`) after changes to validate the end-to-end flow.
- Keep only one Windsurf instance per target folder to avoid ambiguous window selection.

## Limitations

- Requires `wmctrl` and `xdotool` and an X11 session. Wayland support is not covered.
- Relies on window titles containing the folder name when PID lookup fails.
- Focus and keyboard automation can fail if another application steals focus.
- The Windsurf window must stay focused while prompts are sent, so the system is not usable
  for other tasks during prompt automation.
- The hook runs only after a Cascade response, so failures before the first response will
  prevent the loop from starting.

## Configuration

The hook creates a `.cascade-wiggum.json` file in the target folder with the following structure:
```json
{
  "windsurf_pid": 12345,
  "prompt_file": "your_prompt.md",
  "max_iterations": 10,
  "current_count": 0,
  "test_file": "/path/to/expected/file.txt",
  "startup_wait": 10.0,
  "created_at": "/path/to/target/folder"
}
```

## Files

- `post_cascade_response.py` - The main hook script that runs after each Cascade response
- `cascade-wiggum.py` - Initialization script to set up the configuration
- `.cascade-wiggum.json` - Configuration file created by the init script
