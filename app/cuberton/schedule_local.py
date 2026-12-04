"""Local scheduler entry (Paste 7): build the next queued episode, then stop.

Automation stops at packaged files plus READY.txt (the list Aidan reviews
before posting by hand). Nothing is uploaded or scheduled to post.

Example scheduler entries (print-only; install them yourself if you want them).
No fixed cadence yet; the example runs three times a week:

  macOS / Linux (crontab -e), Mon/Wed/Fri at 07:00:
    0 7 * * 1,3,5 cd /path/to/MoneyPrinterTurbo && .venv/bin/python -m app.cuberton.schedule_local >> storage/cuberton/schedule.log 2>&1

  Windows (Task Scheduler, one line in an admin prompt):
    schtasks /Create /SC WEEKLY /D MON,WED,FRI /ST 07:00 /TN "Cuberton next episode" /TR "cmd /c cd /d C:\\path\\to\\MoneyPrinterTurbo && .venv\\Scripts\\python -m app.cuberton.schedule_local"
"""

import os
import sys

CRON_EXAMPLE = ("0 7 * * 1,3,5 cd /path/to/MoneyPrinterTurbo && .venv/bin/python -m app.cuberton.schedule_local "
                ">> storage/cuberton/schedule.log 2>&1")
WINDOWS_EXAMPLE = ('schtasks /Create /SC WEEKLY /D MON,WED,FRI /ST 07:00 /TN "Cuberton next episode" /TR '
                   '"cmd /c cd /d C:\\path\\to\\MoneyPrinterTurbo && .venv\\Scripts\\python -m app.cuberton.schedule_local"')


def main() -> int:
    from app.cuberton import queue, runner, settings

    print("Example scheduler entries (not installed):")
    print("  cron:   " + CRON_EXAMPLE)
    print("  Windows: " + WINDOWS_EXAMPLE)
    n = queue.next_episode()
    if n is None:
        print("queue empty")
        return 0
    ctx = runner.run_episode(n)
    packaged = ctx.get("packaged_file")
    if packaged:
        ready = os.path.join(settings.resolve_path(settings.output_dir()), "READY.txt")
        with open(ready, "a", encoding="utf-8") as f:
            f.write(os.path.basename(packaged) + "\n")
        print(f"ready: {packaged}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
