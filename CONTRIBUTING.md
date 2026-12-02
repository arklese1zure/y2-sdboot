# Contributing

This project was made on one Y2. The most valuable contributions are **reports from other units**:
which firmware they run, whether the patches apply, and how far a card boots.

## Reporting

Open an issue with one of the templates:

- **Bug / card doesn't boot**: what you ran, its full output, what the Y2 does, and if possible
  a serial log.
- **New unit or firmware**: the output of
  `python3 tools/build_bootchain.py --boot1 dumps/boot1.bin --user dumps/user96.bin --check`.
  Hashes identify a build; never attach the dumps themselves (they contain MediaTek's code and your
  unit's calibration data).
- **ROM support**: a ROM you'd like to boot, or one you've got working.

## Changes

- Patches check the original bytes before changing them and refuse anything else.
- Card scripts use `tools/lib.sh` (`check_disk`, `confirm`, `write_at`): refuse mounted or
  too-small disks, ask for `YES`, read back what they wrote.
- No binaries from MediaTek, Innioasis or the ROMs in the repository: scripts that work on the
  owner's own files instead.
- Shell scripts: `bash -n` / `sh -n` clean; Python: standard library only where possible.

By contributing you agree that your contribution is licensed under GPL-2.0-only.
