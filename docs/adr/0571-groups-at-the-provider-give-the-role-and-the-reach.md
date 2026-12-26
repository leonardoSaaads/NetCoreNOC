# 571. Groups at the provider give the role and the reach

Release: v0.32.0

- **Decision**: an admin writes which group gives which role, and on which brokers and customers. **No
  rule matches, no access.** Several match: the highest role wins, and only the rules that give it say
  how far it reaches. An account of the provider's has its role and reach read-only here, and a
  change of either ends its sessions.
- **Reason**: the provider says who is in a group; only this appliance says what a group may do. So a
  provider that is taken over can move people between the groups an admin listed, and nothing more.
- **Why not the union of everything**: someone who reads all brokers and edits one would become an
  editor of all of them, a power no rule names.
- **An existing account is never tied by its name**: whoever can choose a username at the provider would
  choose an administrator's. A sign-in under the name of an account with a password is refused, and an
  admin moves the account, one by one, after a step-up. Afterwards it is tied to `sub`, which the
  provider does not reuse, so a rename there is a rename here.
