# 602. Any file may go in a case, and no format needs a module

Release: v0.34.0

- **Context**: a case needs the log, the configuration, a packet capture, a BGP dump or a backup as often as the OTDR
  trace of #595, which kept traces and pictures only. A module per format (`log.py`, `backup.py`…) would make every
  new one a release, and what is worth looking for in a log differs by customer and by vendor.
- **Decision**: a file goes through four steps, and a new kind writes no code in any. **Collect** is the customer's
  document: a routine's step says `keep: {as, hide, mark}`, a plugin's action says `brings`, or a person attaches. **Recognise** is one table (`engine/noc/filetypes.py`), a line per kind, for its name
  and icon. **Hide** takes the secrets out (#603). **Show** is one table by what the bytes are: a trace, a picture,
  text, JSON, or bytes to download (`ui/app/views/noc/files/fileviewer.js`).
- **The model** is a support bundle's: Troubleshoot's collectors, redactors and analysers are one document of each
  application, and JupyterLab picks what draws an output from a registry by its type.
- **A binary format is read by the customer's plugin** (#604), which is given the file. The OTDR trace alone has a
  reader here, because its numbers decide what a routine does next.
- **Supersedes the part of #595 that kept nothing else.** Refusing a configuration kept its secrets out of the case;
  now they are taken out of it instead, and the file is useful. One thing is refused: a **program**, by its name or
  its first bytes, since a case is opened on an engineer's own computer.
- **Limits**: 12 MiB a file, as a customer's document; 60 files and 96 MiB a case. A longer answer keeps its first
  12 MiB and says it was cut. A file is served as a download or a picture, never as a page.
- **A file can be taken out**, by who attached it or an admin: its bytes are erased, and its name, who and when stay.
  The feed is never edited, so it quotes no line of a file, only how many there are.
- **Measured** on k3s with a 12 MiB log of 104 647 lines: about 0.1 s to read a page or search it, 0.06 s for the case
  asked for meanwhile, and 4 s to collect it over SSH and hide 15 193 secrets, off the loop that receives traps.
- **Trade-off**: a capture is a download until the customer adds a reader. Files are in the database, so a backup of
  it carries them.
