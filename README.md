# deskbooking

This repository currently contains a standalone guide and helper script for mapping a Windows `P:` CIFS/SMB drive on Linux.

## Files

- `p-drive-cifs-linux-guide.html` - copy/paste-friendly Windows and Linux commands for discovering a mapped `P:` drive, mounting the same CIFS/SMB share on Linux, and updating path references.
- `replace_p_drive_paths.py` - dry-run-first Python utility that replaces Windows `P:\...` or `P:/...` references with a Linux mount path such as `/mnt/pdrive/...`.

## Quick use

Open `p-drive-cifs-linux-guide.html` in a browser and follow the steps. To scan a project for Windows drive references without writing changes:

```bash
python3 replace_p_drive_paths.py /path/to/project --linux-root /mnt/pdrive
```

When the dry-run output looks correct, apply replacements:

```bash
python3 replace_p_drive_paths.py /path/to/project --linux-root /mnt/pdrive --write
```
