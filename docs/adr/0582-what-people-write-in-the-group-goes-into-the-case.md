# 582. What people write in the group goes into the case

Release: v0.33.0

- **Context**: troubleshooting happens in the customer's group while the case stands still.
- **Decision**: a document may say how to read what is written there (`hear`). `/case_42 text`,
  `/caso-exemplo text` or an answer to the case's message posts it in that case, as the customer's own words; the
  name alone answers with the case. What the NOC writes to everyone goes back to the group.
- **Only this customer's open cases are looked among**, so another customer's title is a name of nothing, and
  the answer is the same as for one that never was.
- **Who may write is who is in the room**: the one chat the plugin is set up with. A name in a chat proves
  nothing, so it is shown beside the plugin's and gives no right. For an agent it is data, as an email is.
- **Asked for, not received**: the appliance polls every 3 s, so nothing new listens on the network and a NOC
  behind a firewall works. The post and the cursor move in one transaction: nothing is lost or posted twice.
- **Trade-off**: one bot for each customer, because Telegram gives an update to one reader alone.
- **Left out**: a plugin's own inbound webhook, and Slack's thread replies, which need a request for each thread.
