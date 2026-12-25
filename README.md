# ReTech | Electronics resale marketplace

## Local demo on Windows

From this folder with Python 3.12, create a virtual environment if missing and run the following in PowerShell.

    python -m venv .venv
    .venv/Scripts/python -m pip install -r requirements.txt
    $env:APP_ENV = "development"
    .venv/Scripts/python -m flask init-db
    .venv/Scripts/python -m flask run

Open http://127.0.0.1:5000/signup and choose a unique username and a password of 12–128 characters. Use /sell to publish, then open /shop in a second account. Only the seller sees Remove my listing. Development uses instance/retech.db unless DATABASE_URL is set. A generated development signing key expires on restart.

Run .venv/Scripts/python -m unittest -v for isolated SQLite tests. The GitHub Actions workflow runs the same suite with PostgreSQL. TEST_DATABASE_URL must point to a disposable database because the suite creates tables and records.

## VPS lab with Docker Compose

Generate independent random values for SECRET_KEY, APP_DB_PASSWORD and POSTGRES_PASSWORD using python -c "import secrets; print(secrets.token_hex(32))". Use hex for database passwords to keep the URL valid. Keep these in an untracked .env. Also generate MFA_KEY as described below. Keep existing keys on subsequent runs.

    docker compose config --quiet
    docker compose up --build -d
    docker compose ps
    curl http://127.0.0.1:8080/readyz
    docker compose logs web1 web2

NGINX distributes requests between two Gunicorn containers. Both use the same signing key and PostgreSQL volume. Refresh /shop several times and compare access logs. Stop web1, check /readyz through the proxy, then restart web1. A failed in-flight write may require retrying. This demonstrates process redundancy on one host. Losing the VPS still takes down the stack.

Use SSH port forwarding for a remote lab. Keep the loopback binding. This demo uses HTTP and a separate PostgreSQL bootstrap role for setup and a restricted role for web requests. For public deployment use the plan below. Rate limits apply at NGINX only. An upstream proxy needs trusted client IP handling or its users will share a limit.

## AWS plan for two projects

1. ReTech renders Jinja HTML inside Flask. Deploy its Dockerfile to a load-balanced Elastic Beanstalk Docker environment. Configure port 8000, an ACM certificate, HTTPS redirection, health checks on /readyz and at least two EC2 instances across availability zones. Use /healthz for process liveness. Configure AWS WAF rate rules for login, signup and AI routes because this deployment bypasses Compose NGINX.
2. Place RDS PostgreSQL in private subnets. Restrict 5432 to the application and migration security groups. Use encrypted storage, automated backups and a restore drill. Use a dedicated schema owner for flask init-db once before sending traffic. Grant the runtime role only schema usage, required table operations and sequence access. init-db creates missing tables without inserting data or upgrading existing schemas. For optional local sample listings, run flask seed-demo in development after initialization. Introduce versioned migrations before changing tables.
3. Set APP_ENV=production and inject SECRET_KEY and DATABASE_URL from a secret store. Example format postgresql+psycopg://USER:PASSWORD@HOST:5432/retech?sslmode=verify-full&sslrootcert=/path/to/rds-ca.pem. Install the CA bundle in the runtime image. Share a random 32-byte signing secret across replicas. Configure CloudWatch alarms for unhealthy targets, 5xx errors, latency, database connections and disk space. Set a budget alert before provisioning.
4. For a second independent app, use Amplify hosting, Postgres and sign-in if the framework fits. For shared RDS capacity use distinct databases, roles, secrets and backups appropriate to each app. Revoke public connect privileges and grant each role only its own database. Shared capacity couples maintenance, resource pressure and failure risk. For shared identities plan a common identity provider with separate app clients. ReTech verifies Firebase identities and manages sessions locally.
5. Before real users, test verification and recovery, review third-party scripts, verify TLS and proxy settings, exercise rate limits and load test staging. Review costs for EC2, load balancer, RDS, network and logging. No AWS resources are created by this repository.

## Data and feature boundaries

Existing Firestore accounts are not imported. Retire any exposed passwords and invalidate old secrets. Review historic logs and Firestore access. Require resets before migrating accounts. Google sign-in uses Firebase. Old admin JSON routes are removed. Listings use placeholder images. Checkout, photo storage and cross-device cart sync are unfinished.

AI is optional. Set GEMINI_API_KEY for descriptions (development prefers the project .env over Windows). Restart Flask after changes. DESCRIPTION_MODEL overrides the default Gemini model. Set both CUSTOM_SEARCH_KEY and CSE_ID for optional web context, and optionally CHAT_GEMINI_API_KEY for chat in the Flask process. Compose does not forward AI keys by default. Chat retains recent messages per account and sends context to an external provider. Avoid sensitive information.


## Firebase Google sign-in

1. Open https://console.firebase.google.com/ and select the existing project or create one.
2. Under Project settings > General > Your apps, choose the Web icon, register ReTech and select the Config snippet. Hosting is optional.
3. In Authentication > Sign-in method enable Google, choose a support email and save.
4. In Authentication > Settings > Authorized domains add localhost, 127.0.0.1 and the deployed hostname as needed. Enter hostnames without a scheme, path or port.
5. Copy the public web fields into .env and the deployment environment. Never put service account credentials in these fields.

       FIREBASE_API_KEY=apiKey
       FIREBASE_PROJECT_ID=projectId
       FIREBASE_AUTH_DOMAIN=authDomain
       FIREBASE_APP_ID=appId

6. Run flask init-db with the intended database selected and restart Flask. Open /login and choose Continue with Google. Use the same project for returning users. Existing email/password accounts stay separate and require their original login.

See https://firebase.google.com/docs/auth/web/google-signin and https://firebase.google.com/docs/web/setup

## Security controls and deployment checks

Run flask init-db before deploying the session and throttle changes. The login_session and request_window tables must be writable by the runtime database role. Old sessions require a fresh sign-in. Sign-in creates an eight-hour server-side session. Logout revokes the current session. The browser cookie carries an opaque session identifier, local account ID and CSRF state.

The app applies fixed one-minute windows across workers. Authentication allows 30 submissions per direct network peer and password login allows 10 per normalized identifier. AI requests share 15 per account and listing submissions allow 10 per account. Behind a reverse proxy the direct peer may be shared. Configure edge limits and trusted forwarding for the actual network topology before scaling. Arbitrary client forwarding headers are ignored.

Set TRUSTED_HOSTS to a comma-separated list of approved hostnames in production. Include the load balancer health check host or configure a dedicated health listener. Development defaults to loopback. Require HTTPS, verify database certificates, restrict database permissions, and test restore procedures.

### Authentication and secret configuration

- Generate MFA_KEY once with python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())". Use separate values for MFA_KEY and SECRET_KEY. Keep both stable across workers, back them up securely and plan migration before rotation. Losing MFA_KEY requires users to use recovery codes. Rotating SECRET_KEY invalidates recovery codes and sessions.
- Enable Email/Password and Google in Firebase Authentication. ReTech uses standard Firebase address verification links, not passwordless sign-in. No SMTP server is needed. Open the link then return to /login. Signing in with an unverified password account requests a fresh link. No ReTech session is issued until Firebase verifies the address.
- Existing local accounts must first prove their local password. On success ReTech registers that email and password with Firebase and retains the local profile and listings. Existing Firebase account conflicts are not automatically linked. New authenticator enrollment is retired. Existing enrollments retain their second factor and recovery code.
- For Google login set the four public Firebase fields described above. Production also requires Google Application Default Credentials with firebaseauth.users.get for the configured project. Prefer workload identity federation on AWS. With CHECK_FIREBASE=1 in development, or always in production, sign-in checks recent authentication and each protected request verifies account status and validSince with Identity Toolkit. An unavailable provider blocks access. Validate quota and latency in staging. No private Google credentials belong in web config or the repository.
- Set TRUSTED_PROXY_CIDRS to the narrow, dedicated ingress subnet(s) only when a single trusted reverse proxy supplies the last X-Forwarded-For and overwrites X-Forwarded-Proto. Restrict the application port by security group to that proxy. Production rejects HTTP except /healthz and /readyz. Use an HTTPS listener and an HTTP-to-HTTPS redirect at the edge. Ensure health probes use an allowed host.
- Set DATABASE_URL with sslmode=verify-full and sslrootcert pointing at the mounted RDS CA. Run flask init-db as schema owner. Provision a dedicated non-owner role retech_app with CONNECT on the application database and apply grants.sql as schema owner. Do not use compose_roles.py on RDS. Verify the role has no inherited administrative grants and remove public database access.
- The local Compose stack is a development lab only. It uses a dedicated proxy subnet and requires fresh passwords, a stable MFA key and signing secret. Existing database volumes keep their original bootstrap password. Rebuild after changes. Set a non-conflicting subnet if necessary.

### Checks before rollout

Use npm ci --ignore-scripts and npm run build when changing templates, utility classes or browser dependencies. Serve the committed CSS and vendor files. The content policy uses nonces for inline scripts and allows inline styles for existing components. Google login still uses external Google SDKs. CI checks Python and npm advisories and runs tests using a restricted PostgreSQL role. Treat any failed job as a release blocker.

Send server logs to CloudWatch with retention and restricted access. Alarm on increased 401/403/429 rates, 5xx errors and readiness failures. Verify HTTPS, WAF, secret access, Google revocation, Firebase verification email delivery, backups and recovery in a separate AWS staging environment. Do not put credentials, email codes or cookies in logs.
