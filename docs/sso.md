# Single sign-on

People sign in with your organization's accounts, and their groups there decide what they may do
here. Everything is on **Settings → Single sign-on**. The decisions behind it are [#570](adr/0570-people-sign-in-through-one-openid-connect-provider.md)
to [#574](adr/0574-the-super-admin-keeps-a-password-for-emergencies.md).

One provider, over **OpenID Connect**: Keycloak, Microsoft Entra ID, Okta or any other that speaks it.
One that speaks only SAML, or several at once, [join through Keycloak](#saml-or-several-providers).

## Switch it on

1. **The console needs an https address** people use, such as `https://noc.example.com`
   ([TLS](configure.md#environment-variables)). The provider sends them back to it.
2. At the provider, create an application with the two addresses the screen shows:

   | | |
   |---|---|
   | Redirect address | `https://noc.example.com/api/login/sso/callback` |
   | Back-channel logout (optional) | `https://noc.example.com/api/login/sso/logout` |

3. Here, write the **issuer**, the **client ID** and the **client secret**. A provider whose certificate
   your own authority signed needs that authority, in PEM, under **Details**.
4. **What each group gives**: a group's name (or its identifier), a role, and the brokers and customers it
   reaches. Someone in none of them cannot sign in. In several, the highest role wins, with the reach of
   the groups that give *that* role.
5. **Test the sign-in.** It is a whole sign-in, in a window, with what is on the screen. It shows who the
   provider said you are, your groups, the role you would have, and whether a second factor was proved.
   A connection nobody tested cannot be switched on.
6. Tick **Offer "Sign in with …"** and save.

The appliance talks to the provider directly, over https: its address must be reachable from the
server, not only from people's browsers. On Kubernetes, `networkPolicy.egress.restrict` lets it out on
port 443 alone; add any other port to `networkPolicy.egress.extra`.

## At the provider

### Keycloak

Tested with 26.8.

1. **Clients → Create client**: OpenID Connect; **Client authentication** on; **Standard flow** only.
2. **Valid redirect URIs**: the redirect address. Under *Logout settings*: **Front channel logout** off,
   **Backchannel logout URL**, **Backchannel logout session required** on.
3. **Credentials**: the client secret. The issuer is `https://<server>/realms/<realm>`.
4. **Client scopes → `<client>-dedicated` → Add mapper → By configuration**:
   - **Group Membership**, claim name `groups`, *Full group path* off;
   - **Authentication Method Reference (AMR)**, so the token says how the person signed in.
5. **Authentication → browser →** the settings of **OTP Form**: *Authenticator Reference* `otp`, and
   *Authenticator Reference Max Age* as long as the realm's **SSO Session Max** (`36000` is ten hours).
   ⚠ With no maximum age, the first sign-in proves its second factor and the next ones do not.

### Microsoft Entra ID

Written from Microsoft's documentation; not yet tried against a tenant.

1. **App registrations → New registration**: this directory only; redirect URI of type **Web**.
2. The issuer is `https://login.microsoftonline.com/<tenant ID>/v2.0`; the client ID is the
   *Application (client) ID*. **Certificates & secrets → New client secret**: copy its *value*.
3. **Token configuration → Add groups claim → Groups assigned to the application**. A group arrives as its
   **object ID**: write that in the rule. With *all groups*, someone in more than 200 has none in the
   token.
4. **Token configuration → Add optional claim → ID → `auth_time`**. Without it, people cannot confirm
   what asks for a confirmation.
5. The token does not say whether a second factor was used. Require it with **Conditional Access** and
   choose *I trust the provider to ask for one*.

### Okta

Written from Okta's documentation; not yet tried against an organization.

1. **Applications → Create App Integration → OIDC → Web Application**; the redirect address as *Sign-in
   redirect URI*.
2. The issuer is `https://<organization>.okta.com`.
3. **Sign On → OpenID Connect ID Token → Groups claim filter**: `groups`, *matches regex*, the groups that
   work here (`^noc-.*`). Under **Details** here, add the scope `groups`.

### SAML, or several providers

Put Keycloak between. In its realm, **Identity providers → SAML v2.0** takes your provider's metadata, and
a mapper turns its group attribute into Keycloak groups. This console then sees Keycloak alone, as above.

### Google

Google's OpenID Connect has no groups in its tokens and cannot be asked to sign someone in again. Put
Keycloak between.

## People who already have an account here

A sign-in at the provider is **never** tied to an account with a password by its name: whoever can choose
a username there would choose an administrator's. Such a sign-in is refused, and an admin moves the
account: **People & access → the person → Security → Move to …**, with the username they have there. Their
password and authenticator here are forgotten. *Give them a password here…* is the way back.

The super admin's account cannot be moved.

## Provisioning (SCIM 2.0)

Without it, people appear at their first sign-in, and someone who leaves is out at their next one. With it,
the provider creates them, moves them between groups and switches them off as that happens there; whoever
is switched off is signed out at once.

**Provisioning → Make a token** shows it once. Give the provider that token and the address
`https://noc.example.com/api/scim/v2`:

* **Entra ID**: Enterprise applications → the application → Provisioning → *Automatic*; the address is the
  *Tenant URL*, the token the *Secret token*. Map `userPrincipalName` to `userName`, and use the same
  claim as the **Username claim** under Details here.
* **Okta**: General → *Enable SCIM provisioning*; unique identifier `userName`; authentication *HTTP Header*.
  Push the groups under **Push Groups**.

What to know:

* **Once the provider pushes a group's members, that group is SCIM's**: what a sign-in's token says of it no
  longer counts. Push all of its members, or none.
* Accounts with a password do not exist for it: they are not listed, and creating one of the same name is
  answered 409.
* It gives no role. Your rules do.

## When the provider is down

The super admin always has a password and an authenticator here. Under **Passwords** choose who else may use
one:

* **Whoever has one**: accounts made here work beside the provider's.
* **Only the super admin, for emergencies**: the sign-in card says *Emergency access*; every other password
  is refused. Each such sign-in is `login.emergency` in the audit log, a warning in the bell for a day, and
  an email to every admin.

Keep that password and a set of recovery codes where two people can reach them, and use them once every
few months: a way in nobody has tried may not be one. **Settings → System → Availability**, and the bell, say if
the super admin could not get in today. With both lost, `python -m netcorenoc admin reset-password` on the server gives a
new password ([how](troubleshoot.md#i-forgot-my-password)).

## Before something that matters

Revealing a credential, switching agents on or deleting a person asks who is there again. Someone the
provider signs in confirms **there**, in a window that asks for their credentials and closes itself. The
provider must say when it asked (`auth_time`); the test shows whether it does.

## When it does not work

The person reads one sentence; the reason is in **Audit log** (`login.fail`, with `via: sso` in its
details) and in the appliance's log. The common ones are in
[`troubleshoot.md`](troubleshoot.md#single-sign-on-refuses-someone).
