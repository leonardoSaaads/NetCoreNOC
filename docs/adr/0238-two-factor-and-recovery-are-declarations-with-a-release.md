# 238. Two-factor and recovery are declarations with a release named, and no mechanism

Release: v0.15.3

- **Decision**: the sign-in card and the account screen carry a short, permanently visible
  statement that two-factor authentication is not available, that **v0.17.0** brings it, and that it
  will be **required for admins**. Recovery says what an operator does today: restart the appliance
  and read the new password from its log (#234). No TOTP, no secret, no email, no schema, no
  disabled control.
- **Reason**: v0.13.0 refused *"coming soon"* panels and the detail panel then spent seventeen
  screens holding a placeholder for a feature one view used (#219). A sentence that is true is not a
  placeholder; a greyed-out button promising a mechanism that does not exist is. Naming the release
  is what makes it a commitment rather than an apology.
- **Measured**: the statement is two lines on two screens and reserves **no region on the other
  fifteen**, which is the specific failure #219 recorded.
