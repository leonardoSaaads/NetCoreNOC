# 595. The OTDR trace comes to the case

Release: v0.34.0

- **Context**: for every fibre cut someone opens the VPN, then the equipment, starts the OTDR, waits, copies the file
  out and attaches it. Customers asked whether a routine could do it.
- **Decision**: three things a routine can now do. A command that **measures** (`otdr-start` on a Cisco NCS 1010,
  `start-otdr-trace` on a Ciena 6500) runs from the *diagnostic* level, as a ping does, and never with `force`. A step
  **fetches** one file by SFTP, with the device's own credential. A **plugin** may answer with one, which reaches a
  fibre monitoring system or an element manager by its API.
- **What is kept is a trace or a picture, by its bytes**: a `.sor` file this appliance reads, a PNG, a JPEG. Anything
  else is dropped where it arrived, so a routine is not a way to copy a configuration or a key out of a device. At
  most 4 MiB a file and 60 files a case.
- **The trace is drawn, not pictured.** Equipment writes the trace in one format, Telcordia SR-4731, and no image.
  `engine/noc/otdr.py` reads it: the curve, the events, where the fibre ends and what it loses. The console draws it,
  the *Picture* button saves it as a PNG for a carrier's ticket, and a routine tests `end_km` like any number.
- **No library**: the one maintained reader is GPL-3, and this file is the device's: about 300 lines of bounded reads,
  every count with a ceiling, compared against that reader's results on public samples without taking its code.
- **Who reads it**: whoever reads the post it came with, in the case's scope; otherwise it does not exist.
- **Trade-off**: equipment that gives its trace in no file, no API and no command stays outside. Older traces (the
  format's first version) are read; a vendor's own format is not.
