# 앱 코드는 리플렉션을 쓰지 않아 기본 규칙으로 충분

# 구글 로그인(Credential Manager): 구글 플레이 서비스 쪽 구현을 이름으로 찾음
-if class androidx.credentials.CredentialManager
-keep class androidx.credentials.playservices.** { *; }
