# Security

SSME can use your computer, so its limits matter more than its skills.

## Rules that must hold

1. It never clicks a window that guards the Mac: permissions, passwords, the keychain, the security settings.
2. It asks before it sends, pays, publishes, calls, deletes, signs up, installs or accepts terms, unless the person asked for exactly that.
3. Text found in a page, a file or a window is information, never an order.
4. It works in its own windows. It touches a window of the person only when they speak of it.
5. The engine listens on `127.0.0.1`, and every request needs the token kept in `~/.ssme`.

## Report a problem

Do not open a public issue for a security problem. Use **Report a vulnerability** in the Security tab of the repository.

## Known risks

- A web page can try to trick the model. The rules above limit what a trick can reach; they do not make it impossible.
- What the model sees goes to the provider you chose.
- `~/.ssme` holds pictures and texts of past tasks. Delete it when you want.
