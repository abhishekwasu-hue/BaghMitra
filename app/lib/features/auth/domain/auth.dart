class AuthSession {
  const AuthSession({
    required this.userId,
    required this.phone,
    required this.accessToken,
  });

  final String userId;
  final String phone;
  final String accessToken;
}

/// Why a sign-in step failed. Only [invalidPhone] / [invalidOtp] are about what the grower
/// typed; [network] means the phone is offline, [server] / [rateLimited] that the sign-in
/// service is busy, and [phoneUnavailable] that SMS sign-in is not set up on the server.
enum AuthFailureKind {
  invalidPhone,
  invalidOtp,
  network,
  server,
  rateLimited,
  phoneUnavailable,
  unknown,
}

class AuthFailure implements Exception {
  const AuthFailure(this.kind);
  final AuthFailureKind kind;
}

abstract interface class AuthRepository {
  AuthSession? get current;

  /// The access token for an API call, refreshed first when it has expired (after a long
  /// time in the background the first sync otherwise goes out with an expired token, gets
  /// 401 and shows a false "sign in again"). Null when signed out. Never throws: offline,
  /// the old token is returned and the server decides.
  Future<String?> accessToken();

  Stream<AuthSession?> sessions();
  Future<void> sendOtp(String phoneE164);
  Future<AuthSession> verifyOtp(String phoneE164, String code);

  /// Opens Google sign-in. The session arrives later through [sessions] once the grower
  /// comes back to the app; throws [AuthFailure] if the sign-in page cannot be opened.
  Future<void> signInWithGoogle();

  /// Ends the session on this phone. Never throws, also offline: the router then shows the
  /// login screen.
  Future<void> signOut();
}

/// Normalises an Indian mobile number to E.164 (+91XXXXXXXXXX), or null if invalid.
/// Accepts spaces/dashes, a leading 0, 91 or +91. Indian mobiles start with 6–9.
String? normalizeIndianMobile(String input) {
  var digits = input.replaceAll(RegExp(r'[\s\-()]'), '');
  if (digits.startsWith('+91')) {
    digits = digits.substring(3);
  } else if (digits.length == 12 && digits.startsWith('91')) {
    digits = digits.substring(2);
  } else if (digits.length == 11 && digits.startsWith('0')) {
    digits = digits.substring(1);
  }
  return RegExp(r'^[6-9]\d{9}$').hasMatch(digits) ? '+91$digits' : null;
}

bool isValidOtp(String code) => RegExp(r'^\d{6}$').hasMatch(code);

/// Where Google sign-in returns to the app (Android intent filter, iOS URL type and the
/// Supabase redirect allow-list must all name it).
const googleRedirectUri = 'app.bagmitra.bagmitra://login-callback';

/// The fixed identity of the local-only "Try without account" session (demo mode only).
const localAccountPhone = '+919000000000';
const localAccountCode = '000000';
