# Identity provider boundary

The identity domain depends on the `IdentityProvider` protocol in
`ports/identity_provider.py`. Concrete vendors belong under infrastructure
adapters and are selected only by trusted deployment configuration.

## Configuration

- `IDENTITY_PROVIDER=firebase`: built-in Firebase Admin adapter (current default).
- `IDENTITY_PROVIDER=path.to.factory`: import a zero-argument factory/class
  implementing `verify_token(token)` and `revoke_session(provider_subject)`.

Never accept provider names or import paths from API request parameters. Do not
place provider SDK calls in domain models, selectors, or business services.
Firebase remains the current adapter; introducing another provider does not
require changing the Nexora identity model or session API.
