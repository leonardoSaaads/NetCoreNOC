/* The window a confirmation at the identity provider ran in closes itself (ADR #573). The console
 * cannot always do it: a provider's page may cut the tie between the two windows. */
globalThis.close();
