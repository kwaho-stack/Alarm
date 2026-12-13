plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

// 빌드 번호(GitHub Actions run number) → 버전. 손으로 빌드하면 1
val buildNo = (System.getenv("GITHUB_RUN_NUMBER") ?: "1").toInt()

android {
    namespace = "com.gyeotduri.desk"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.gyeotduri.desk"
        minSdk = 26
        targetSdk = 35
        versionCode = buildNo
        versionName = "0.1.$buildNo"
    }

    signingConfigs {
        // 개발용 고정 키(keystore/README.md) — 매번 같은 키라 덮어 설치 가능
        create("dev") {
            storeFile = rootProject.file("keystore/dev.jks")
            storePassword = "gyeotdev"
            keyAlias = "gyeot"
            keyPassword = "gyeotdev"
        }
    }

    buildTypes {
        debug {
            signingConfig = signingConfigs.getByName("dev")
        }
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            signingConfig = signingConfigs.getByName("dev")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
    buildFeatures {
        compose = true
    }
    lint {
        // CI 빌드가 경고 때문에 멈추지 않게(검사 결과는 리포트로만)
        abortOnError = false
        checkReleaseBuilds = false
    }
    // 데스크톱 프로그램과 같은 공휴일 표(app/kr_holidays.json)를 그대로 넣음
    sourceSets["main"].assets.srcDir(layout.buildDirectory.dir("sharedAssets"))
}

val copySharedAssets by tasks.registering(Copy::class) {
    from(rootProject.file("../app/kr_holidays.json"))
    into(layout.buildDirectory.dir("sharedAssets"))
}
tasks.named("preBuild") { dependsOn(copySharedAssets) }

dependencies {
    val composeBom = platform("androidx.compose:compose-bom:2024.12.01")
    implementation(composeBom)
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.7")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.foundation:foundation")
    implementation("androidx.compose.material3:material3")
    // 구글 로그인(안드로이드 계정 고르기 창)
    implementation("androidx.credentials:credentials:1.3.0")
    implementation("androidx.credentials:credentials-play-services-auth:1.3.0")
    implementation("com.google.android.libraries.identity.googleid:googleid:1.1.1")
    // 구글 캘린더 일정 가져오기(캘린더 읽기 허락 받기)
    implementation("com.google.android.gms:play-services-auth:21.2.0")
    debugImplementation("androidx.compose.ui:ui-tooling")
    implementation("androidx.compose.ui:ui-tooling-preview")

    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20240303")
}
