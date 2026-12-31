/// Build-time configuration. Pass with `--dart-define-from-file=../product.env` plus
/// `--dart-define=API_BASE_URL=...` etc. Nothing secret lives here (anon key is public).
class AppConfig {
  const AppConfig({
    required this.productName,
    required this.apiBaseUrl,
    required this.supabaseUrl,
    required this.supabaseAnonKey,
    required this.devGallery,
    required this.testBuild,
    required this.speechEngine,
    this.sarkariSandesh = '',
    this.phoneLogin = false,
    this.push = false,
    this.marketLink = false,
    this.entitlementPublicKey = '',
    this.testReleasesRepo = '',
    this.playStore = false,
  });

  factory AppConfig.fromEnvironment() => const AppConfig(
    productName: String.fromEnvironment(
      'PRODUCT_NAME',
      defaultValue: 'BaagMitra',
    ),
    apiBaseUrl: String.fromEnvironment(
      'API_BASE_URL',
      defaultValue: 'http://10.0.2.2:8000',
    ),
    supabaseUrl: String.fromEnvironment('SUPABASE_URL'),
    supabaseAnonKey: String.fromEnvironment('SUPABASE_ANON_KEY'),
    devGallery: bool.fromEnvironment('DEV_GALLERY'),
    testBuild: String.fromEnvironment('TEST_BUILD'),
    // Empty unless defined at build time; the analyzer only sees the empty default.
    // ignore: avoid_redundant_argument_values
    testReleasesRepo: String.fromEnvironment('TEST_RELEASES_REPO'),
    speechEngine: String.fromEnvironment(
      'SPEECH_ENGINE',
      defaultValue: 'on_device',
    ),
    // Empty unless defined at build time; the analyzer only sees the empty default.
    // ignore: avoid_redundant_argument_values
    sarkariSandesh: String.fromEnvironment('SARKARI_SANDESH'),
    // Off unless defined at build time; the analyzer only sees the false default.
    // ignore: avoid_redundant_argument_values
    phoneLogin: bool.fromEnvironment('PHONE_LOGIN'),
    // Off unless defined at build time; the analyzer only sees the false default.
    // ignore: avoid_redundant_argument_values
    push: bool.fromEnvironment('PUSH'),
    // Off unless defined at build time; the analyzer only sees the false default.
    // ignore: avoid_redundant_argument_values
    marketLink: bool.fromEnvironment('MARKET_LINK'),
    // Empty unless defined at build time; the analyzer only sees the empty default.
    // ignore: avoid_redundant_argument_values
    entitlementPublicKey: String.fromEnvironment('ENTITLEMENT_PUBLIC_KEY'),
    // Off unless defined at build time; the analyzer only sees the false default.
    // ignore: avoid_redundant_argument_values
    playStore: bool.fromEnvironment('PLAY_STORE'),
  );

  final String productName;
  final String apiBaseUrl;
  final String supabaseUrl;
  final String supabaseAnonKey;
  final bool devGallery;

  /// Short commit id of a CI test build (`--dart-define=TEST_BUILD=<sha>`); empty in real builds.
  final String testBuild;

  /// `on_device` (default) or `cloud`. Bhashini / Sarvam can be added as further engines.
  final String speechEngine;

  /// Feature flag for the Sarkari Sandesh feed (`--dart-define=SARKARI_SANDESH=on|off`).
  /// Unset: on in demo and test builds (they use the built-in sample feed), off otherwise
  /// until the server feed is live.
  final String sarkariSandesh;

  bool get sarkariSandeshEnabled => switch (sarkariSandesh) {
    'on' => true,
    'off' => false,
    _ => demoMode || isTestBuild,
  };

  /// `--dart-define=PHONE_LOGIN=true` once an SMS provider is set up on the Supabase
  /// project. Off by default: the login screen then offers Google only.
  final bool phoneLogin;

  /// Phone OTP sign-in is offered when the build enables it, and always in demo mode (any
  /// six digits sign in locally, nothing is sent).
  bool get phoneLoginEnabled => phoneLogin || demoMode;

  /// `--dart-define=PUSH=true` for a build that carries the Firebase project's
  /// `android/app/google-services.json` (runbook docs/runbooks/push-notifications.md). Off by
  /// default: the app then never starts Firebase and nothing changes for the grower.
  final bool push;

  /// Push alerts need the server, so never in demo mode.
  bool get pushEnabled => push && !demoMode;

  /// `--dart-define=MARKET_LINK=true` for test builds of the market linkage module (spec
  /// v1.5 §5, decision j). Off by default: no market screen or menu entry appears. The server
  /// gate `MARKET_LINK_ENABLED` stays off in production until the owner records the legal and
  /// CA opinions.
  final bool marketLink;

  /// The server's Ed25519 public key for entitlement snapshots, URL-safe base64
  /// (`--dart-define=ENTITLEMENT_PUBLIC_KEY=...`; the API holds the matching
  /// ENTITLEMENT_SIGNING_KEY). Empty: no snapshot verifies, so only the always-free features
  /// are open.
  final String entitlementPublicKey;

  /// `owner/name` of the GitHub repository whose pre-releases hold the Test APKs
  /// (`--dart-define=TEST_RELEASES_REPO`, set by the Test APK workflow); the test build checks
  /// it for a newer APK. Empty in the production Release APK.
  final String testReleasesRepo;

  /// The Google Play App Bundle (`--dart-define=PLAY_STORE=true`, set only on the
  /// appbundle step of the Release workflow). Play updates it: the app never offers the
  /// self-hosted APK (Play's Device and Network Abuse policy).
  final bool playStore;

  bool get isTestBuild => testBuild.isNotEmpty;

  /// Without Supabase credentials the app runs in demo mode (local-only auth).
  bool get demoMode => supabaseUrl.isEmpty || supabaseAnonKey.isEmpty;
}
