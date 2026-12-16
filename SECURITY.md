# Security and data handling

FolioPort currently targets isolated, disposable development libraries on a trusted
computer. The API binds to loopback by default. The optional LAN overlay restricts the interface and client subnet but does not encrypt traffic. Containers and other local users with access
to this machine may be able to reach the API. Access to the Docker daemon also
allows inspection of environment variables and volumes.

- Do not publish this deployment on the internet, share real keys, import production
  data or mount existing database directories. The runtime includes legacy Zend
  Framework 1 code and has not undergone a security review.
- Only authorize browser sessions started by your own client. The session URL
  is sensitive until expiry. Keep it out of request logs, screenshots and issues.
  Passwords are stored as Argon2id hashes. Changing a password does not revoke
  active device keys. The login form requires the exact configured API origin.
- The CLI generates personal keys. Treat output as secret. Never send a key in a
  URL. Use new synthetic accounts for every test.
- Keep the generated environment private. Regenerating it against an existing
  volume will break authentication. Logs, dumps and backup manifests can also
  contain sensitive information.
- Report suspected vulnerabilities privately to the maintainer through GitHub
  private vulnerability reporting if enabled. Otherwise open an issue asking
  for a private contact without technical or personal details.
- Public issues should contain sanitized steps and synthetic records only.

Attachment upload authorizations are valid for up to an hour. Download URLs expire
after 60 seconds. Treat the URLs and multipart fields as credentials. The service
stores private bytes outside the document root and never unpacks client archives.
The MD5 field is part of the sync protocol. It is not a signature or a trust
decision about file content. Keep backups of both persistent volumes. Unregistered
uploads and unreferenced objects can consume disk space, so monitor free space.
