---
name: Hardware report
about: You ran the driver on your own scanner (it worked, or it did not)
labels: ''
---

<!--
If something failed: power-cycle the scanner; do not retry motor commands
(load, scan, eject, home) from an unknown state. See
https://github.com/cgillinger/opticfilm135i-linux/blob/master/docs/hardware-safety.md

Do not attach scanned photos you do not want to be public.
-->

- Driver version (output of `python -m of135i version`):
- OS and Python version:
- How the scanner is connected (direct port, hub, dock, virtual machine):
- Holder (film strip, slide, ...) and film type:
- Exact command:
- Exit code:
- Had the scanner been power-cycled before the command?
- Any unusual sound or movement?

**Output** (about the last 30 lines; check it for your user name or other
paths before posting)

```
```

**Sidecar:** attach the `.diag.json` file of the affected scan, if one was
written. It holds transport and calibration data and the settings of the run,
and also file paths as the driver got them (for example `output` and
`cal_data`), which can include your user name. Search the file for your user
name and home directory and edit them out first.
