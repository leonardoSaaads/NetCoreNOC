# 604. A plugin is given a file, or brings one

Release: v0.34.0

- **Context**: a capture or a BGP dump says nothing on a screen, and its reader is a program (tshark, bgpdump) with its
  own releases and its own flaws. Inside the appliance it would read hostile bytes beside the vault.
- **Decision**: an action's input may be `type: file`. It receives a file of **the case it runs for**: `{capture}` is
  its name, `{capture|base64}` its bytes, `{capture|contents}` its text, and `files:` or `file:` sends it whole.
  `ends: [pcap, pcapng]` says which it reads, so the screen offers it for those alone. `brings: now.pcapng` makes an
  action's answer a file of the case. What an MCP server answers as an image or a resource is one too.
- **Where it is used**: a routine passes what an earlier step brought (`"{capture.file}"`), an agent or a person gives
  the file's number, and the file's window has a button for each action that reads it.
- **Isolated by construction**: the plugin is looked for among the customer's, the file among the case's, and only
  among those the caller may read. A number of another case, or of another customer's, is *no such file*.
- **It is asked first**: *Do you trust this plugin?* says that it learns the files it is given. A document that starts
  to take files is another document, so it stops until an admin of the customer says yes again (#581).
- **Trade-off**: reading a capture needs a small service of the customer's own, over HTTP or MCP.
