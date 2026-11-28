import os
import shutil
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUILD_DIR = ROOT / "build_apk_temp"
SDK_DIR = Path(r"C:\Users\kater\AppData\Local\Android\Sdk")
BUILD_TOOLS = SDK_DIR / "build-tools" / "34.0.0"
ANDROID_JAR = SDK_DIR / "platforms" / "android-34" / "android.jar"
JDK_BIN = Path(r"C:\Program Files\Java\jdk-17\bin")

AAPT2 = BUILD_TOOLS / "aapt2.exe"
ZIPALIGN = BUILD_TOOLS / "zipalign.exe"
D8_JAR = BUILD_TOOLS / "lib" / "d8.jar"
JAVAC = JDK_BIN / "javac.exe"
JAVA = JDK_BIN / "java.exe"
KEYTOOL = JDK_BIN / "keytool.exe"


def run_cmd(cmd: list[str]):
    res = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        raise RuntimeError(f"Error ejecutando {' '.join(str(c) for c in cmd)}:\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}")
    return res.stdout


def main():
    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)
    BUILD_DIR.mkdir(parents=True)

    res_dir = BUILD_DIR / "res"
    (res_dir / "layout").mkdir(parents=True)
    (res_dir / "xml").mkdir(parents=True)
    (res_dir / "values").mkdir(parents=True)
    (res_dir / "drawable").mkdir(parents=True)
    assets_dir = BUILD_DIR / "assets"
    assets_dir.mkdir(parents=True)

    # 1. Copiar recursos XML del widget, icono vectorial neutro y strings
    shutil.copy(ROOT / "android-app" / "app" / "src" / "main" / "res" / "layout" / "widget_sos.xml", res_dir / "layout" / "widget_sos.xml")
    shutil.copy(ROOT / "android-app" / "app" / "src" / "main" / "res" / "xml" / "sos_widget_info.xml", res_dir / "xml" / "sos_widget_info.xml")
    (res_dir / "values" / "strings.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<resources>\n'
        '    <string name="app_name">Alerta Arequipa SOS</string>\n'
        '</resources>\n',
        encoding="utf-8"
    )
    (res_dir / "drawable" / "ic_launcher.xml").write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="108dp"
    android:height="108dp"
    android:viewportWidth="108"
    android:viewportHeight="108">
    <path
        android:fillColor="#1F2937"
        android:pathData="M0,0h108v108h-108z"/>
    <path
        android:fillColor="#DC2626"
        android:pathData="M54,16 L88,32 L88,56 C88,76 73,91 54,96 C35,91 20,76 20,56 L20,32 Z"/>
    <path
        android:fillColor="#FFFFFF"
        android:pathData="M50,34h8v24h-8zM50,64h8v8h-8z"/>
</vector>
""",
        encoding="utf-8"
    )

    # 2. Copiar app_android.html directamente a assets/app_android.html
    html_src = (ROOT / "backend" / "app" / "static" / "app_android.html").read_text(encoding="utf-8")
    (assets_dir / "app_android.html").write_text(html_src, encoding="utf-8")

    # 3. Crear AndroidManifest.xml 100% compatible con Android 5.0 hasta Android 16 (SDK 21 a 34)
    manifest_path = BUILD_DIR / "AndroidManifest.xml"
    manifest_path.write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="com.cayma.alertasos"
    android:versionCode="4"
    android:versionName="2.4-NEUTRO-VOZ">

    <uses-sdk
        android:minSdkVersion="21"
        android:targetSdkVersion="34" />

    <uses-permission android:name="android.permission.INTERNET" />
    <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />
    <uses-permission android:name="android.permission.ACCESS_FINE_LOCATION" />
    <uses-permission android:name="android.permission.ACCESS_COARSE_LOCATION" />
    <uses-permission android:name="android.permission.ACCESS_BACKGROUND_LOCATION" />
    <uses-permission android:name="android.permission.FOREGROUND_SERVICE" />
    <uses-permission android:name="android.permission.FOREGROUND_SERVICE_LOCATION" />
    <uses-permission android:name="android.permission.WAKE_LOCK" />
    <uses-permission android:name="android.permission.POST_NOTIFICATIONS" />
    <uses-permission android:name="android.permission.CAMERA" />
    <uses-permission android:name="android.permission.FLASHLIGHT" />
    <uses-permission android:name="android.permission.RECORD_AUDIO" />
    <uses-permission android:name="android.permission.SEND_SMS" />
    <uses-permission android:name="android.permission.CALL_PHONE" />
    <uses-permission android:name="android.permission.VIBRATE" />

    <uses-feature android:name="android.hardware.camera" android:required="false" />
    <uses-feature android:name="android.hardware.camera.autofocus" android:required="false" />
    <uses-feature android:name="android.hardware.camera.flash" android:required="false" />
    <uses-feature android:name="android.hardware.telephony" android:required="false" />
    <uses-feature android:name="android.hardware.location" android:required="false" />
    <uses-feature android:name="android.hardware.location.gps" android:required="false" />
    <uses-feature android:name="android.hardware.location.network" android:required="false" />
    <uses-feature android:name="android.hardware.microphone" android:required="false" />

    <supports-screens
        android:anyDensity="true"
        android:smallScreens="true"
        android:normalScreens="true"
        android:largeScreens="true"
        android:xlargeScreens="true" />

    <application
        android:allowBackup="true"
        android:icon="@drawable/ic_launcher"
        android:label="SIAT-AQP"
        android:usesCleartextTraffic="true"
        android:extractNativeLibs="false"
        android:theme="@android:style/Theme.DeviceDefault.Light.NoActionBar">

        <activity
            android:name="com.cayma.alertasos.ui.MainActivity"
            android:configChanges="orientation|screenSize|keyboardHidden"
            android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>

        <service
            android:name="com.cayma.alertasos.service.SismoGuardianService"
            android:enabled="true"
            android:exported="false"
            android:foregroundServiceType="location" />

        <receiver
            android:name="com.cayma.alertasos.widget.SosWidgetProvider"
            android:exported="true">
            <intent-filter>
                <action android:name="android.appwidget.action.APPWIDGET_UPDATE" />
            </intent-filter>
            <meta-data
                android:name="android.appwidget.provider"
                android:resource="@xml/sos_widget_info" />
        </receiver>
    </application>
</manifest>
""",
        encoding="utf-8"
    )

    # 4. Compilar recursos con aapt2
    compiled_res_zip = BUILD_DIR / "compiled_res.zip"
    run_cmd([AAPT2, "compile", "--dir", res_dir, "-o", compiled_res_zip])

    gen_java_dir = BUILD_DIR / "gen_java"
    gen_java_dir.mkdir(parents=True)
    unaligned_apk = BUILD_DIR / "unaligned.apk"

    run_cmd([
        AAPT2, "link",
        "-I", ANDROID_JAR,
        "--manifest", manifest_path,
        "--min-sdk-version", "21",
        "--target-sdk-version", "34",
        "-A", assets_dir,
        "--java", gen_java_dir,
        "-o", unaligned_apk,
        compiled_res_zip
    ])

    # 5. Generar MainActivity.java y SismoGuardianService.java (Servicio en Segundo Plano 24/7 con Voz + GPS)
    src_java_dir = BUILD_DIR / "src_java"
    pkg_ui = src_java_dir / "com" / "cayma" / "alertasos" / "ui"
    pkg_service = src_java_dir / "com" / "cayma" / "alertasos" / "service"
    pkg_widget = src_java_dir / "com" / "cayma" / "alertasos" / "widget"
    pkg_ui.mkdir(parents=True)
    pkg_service.mkdir(parents=True)
    pkg_widget.mkdir(parents=True)

    (pkg_service / "SismoGuardianService.java").write_text(
        """package com.cayma.alertasos.service;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.location.Location;
import android.location.LocationListener;
import android.location.LocationManager;
import android.os.Build;
import android.os.Bundle;
import android.os.IBinder;
import android.os.PowerManager;
import android.speech.tts.TextToSpeech;
import com.cayma.alertasos.R;
import com.cayma.alertasos.ui.MainActivity;
import java.util.Locale;

public class SismoGuardianService extends Service implements SensorEventListener, LocationListener {

    private static final String CHANNEL_ID = "alerta_arequipa_bg_channel";
    private SensorManager sensorManager;
    private Sensor accelerometer;
    private LocationManager locationManager;
    private TextToSpeech tts;
    private boolean ttsReady = false;
    private PowerManager.WakeLock wakeLock;
    private long ultimoSismoBgMs = 0L;

    @Override
    public void onCreate() {
        super.onCreate();
        iniciarNotificacionSegundoPlano();
        adquirirWakeLock();

        tts = new TextToSpeech(this, status -> {
            if (status == TextToSpeech.SUCCESS) {
                int r = tts.setLanguage(new Locale("es", "PE"));
                if (r == TextToSpeech.LANG_MISSING_DATA || r == TextToSpeech.LANG_NOT_SUPPORTED) {
                    tts.setLanguage(new Locale("es", "ES"));
                }
                ttsReady = true;
            }
        });

        sensorManager = (SensorManager) getSystemService(Context.SENSOR_SERVICE);
        if (sensorManager != null) {
            accelerometer = sensorManager.getDefaultSensor(Sensor.TYPE_ACCELEROMETER);
            if (accelerometer != null) {
                sensorManager.registerListener(this, accelerometer, SensorManager.SENSOR_DELAY_NORMAL);
            }
        }

        iniciarGuardadoGpsSegundoPlano();
    }

    private void iniciarNotificacionSegundoPlano() {
        Intent notificationIntent = new Intent(this, MainActivity.class);
        PendingIntent pendingIntent = PendingIntent.getActivity(
            this, 0, notificationIntent,
            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE
        );

        Notification.Builder builder;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel channel = new NotificationChannel(
                CHANNEL_ID,
                "Monitoreo Sísmico y GPS en Segundo Plano",
                NotificationManager.IMPORTANCE_LOW
            );
            NotificationManager manager = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
            if (manager != null) {
                manager.createNotificationChannel(channel);
            }
            builder = new Notification.Builder(this, CHANNEL_ID);
        } else {
            builder = new Notification.Builder(this);
        }

        Notification notification = builder
            .setContentTitle("Alerta Arequipa SOS • Activo en 2° Plano")
            .setContentText("Detectando sismos por voz y guardando tu ubicación GPS")
            .setSmallIcon(R.drawable.ic_launcher)
            .setContentIntent(pendingIntent)
            .setOngoing(true)
            .build();

        startForeground(1001, notification);
    }

    private void adquirirWakeLock() {
        try {
            PowerManager pm = (PowerManager) getSystemService(Context.POWER_SERVICE);
            if (pm != null) {
                wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "AlertaArequipa::SismoBgGuard");
                wakeLock.acquire();
            }
        } catch (Exception ignored) {}
    }

    private void iniciarGuardadoGpsSegundoPlano() {
        try {
            locationManager = (LocationManager) getSystemService(Context.LOCATION_SERVICE);
            if (locationManager != null) {
                locationManager.requestLocationUpdates(LocationManager.GPS_PROVIDER, 5000L, 5f, this);
                locationManager.requestLocationUpdates(LocationManager.NETWORK_PROVIDER, 5000L, 5f, this);
            }
        } catch (SecurityException ignored) {}
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        return START_STICKY;
    }

    @Override
    public void onSensorChanged(SensorEvent event) {
        if (event != null && event.sensor.getType() == Sensor.TYPE_ACCELEROMETER) {
            float x = event.values[0];
            float y = event.values[1];
            float z = event.values[2];
            double total = Math.sqrt(x * x + y * y + z * z);
            double delta = Math.abs(total - SensorManager.GRAVITY_EARTH);
            long ahora = System.currentTimeMillis();

            // Aunque la app este cerrada o la pantalla apagada, habla la señal de voz y guarda la ubicacion
            if (delta > 7.5 && (ahora - ultimoSismoBgMs) > 25000L) {
                ultimoSismoBgMs = ahora;
                double impactoG = Math.round((delta / 9.81) * 100.0) / 100.0;
                double richter = Math.min(7.8, Math.max(4.8, Math.round((4.5 + impactoG * 2.5) * 10.0) / 10.0));

                SharedPreferences prefs = getSharedPreferences("alerta_arequipa_bg_prefs", MODE_PRIVATE);
                String lat = prefs.getString("last_lat", "-16.3485");
                String lng = prefs.getString("last_lng", "-71.5458");
                prefs.edit()
                    .putString("ultimo_sismo_bg", "M" + richter + " (" + impactoG + " G) en " + lat + "," + lng)
                    .putLong("ultimo_sismo_ts", ahora)
                    .apply();

                String mensajeVoz = "Alerta sísmica detectada en segundo plano en tu ubicación. "
                    + "Magnitud de impacto: " + richter + " grados Richter. "
                    + "¿Necesitas ayuda? Responde SÍ para enviar tu ubicación o NO para cancelar.";

                if (tts != null && ttsReady) {
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.LOLLIPOP) {
                        tts.speak(mensajeVoz, TextToSpeech.QUEUE_FLUSH, null, "bg_sismo_voice");
                    } else {
                        tts.speak(mensajeVoz, TextToSpeech.QUEUE_FLUSH, null);
                    }
                }

                // Traer la actividad al frente para escuchar la confirmacion de voz
                try {
                    Intent bringFront = new Intent(this, MainActivity.class);
                    bringFront.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
                    bringFront.putExtra("SISMO_SEGUNDO_PLANO_MAG", richter);
                    bringFront.putExtra("SISMO_SEGUNDO_PLANO_G", impactoG);
                    startActivity(bringFront);
                } catch (Exception ignored) {}
            }
        }
    }

    @Override
    public void onAccuracyChanged(Sensor sensor, int accuracy) {}

    @Override
    public void onLocationChanged(Location location) {
        if (location != null) {
            SharedPreferences prefs = getSharedPreferences("alerta_arequipa_bg_prefs", MODE_PRIVATE);
            prefs.edit()
                .putString("last_lat", String.valueOf(location.getLatitude()))
                .putString("last_lng", String.valueOf(location.getLongitude()))
                .putLong("last_gps_ts", System.currentTimeMillis())
                .apply();
        }
    }

    @Override
    public void onStatusChanged(String provider, int status, Bundle extras) {}
    @Override
    public void onProviderEnabled(String provider) {}
    @Override
    public void onProviderDisabled(String provider) {}

    @Override
    public void onDestroy() {
        super.onDestroy();
        if (sensorManager != null) {
            sensorManager.unregisterListener(this);
        }
        if (locationManager != null) {
            try { locationManager.removeUpdates(this); } catch (SecurityException ignored) {}
        }
        if (tts != null) {
            tts.stop();
            tts.shutdown();
        }
        if (wakeLock != null && wakeLock.isHeld()) {
            wakeLock.release();
        }
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
""",
        encoding="utf-8"
    )

    (pkg_ui / "MainActivity.java").write_text(
        """package com.cayma.alertasos.ui;

import android.Manifest;
import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.hardware.camera2.CameraManager;
import android.media.AudioManager;
import android.media.ToneGenerator;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.speech.RecognizerIntent;
import android.speech.tts.TextToSpeech;
import android.telephony.SmsManager;
import android.webkit.GeolocationPermissions;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import java.util.ArrayList;
import java.util.Locale;

public class MainActivity extends Activity implements SensorEventListener {

    private static final int REQ_VOICE_SPEECH = 2001;
    private static final int REQ_PERMISSIONS = 2002;

    private WebView webView;
    private SensorManager sensorManager;
    private Sensor accelerometer;
    private TextToSpeech tts;
    private boolean ttsReady = false;
    private long ultimoSismoDetectadoMs = 0L;
    private volatile boolean morseActivo = false;
    private Thread morseThread;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        solicitarPermisosTiempoReal();
        iniciarServicioSegundoPlano();

        tts = new TextToSpeech(this, status -> {
            if (status == TextToSpeech.SUCCESS) {
                int res = tts.setLanguage(new Locale("es", "PE"));
                if (res == TextToSpeech.LANG_MISSING_DATA || res == TextToSpeech.LANG_NOT_SUPPORTED) {
                    tts.setLanguage(new Locale("es", "ES"));
                }
                ttsReady = true;
            }
        });

        webView = new WebView(this);
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setGeolocationEnabled(true);
        settings.setAllowFileAccess(true);
        settings.setAllowContentAccess(true);
        settings.setMediaPlaybackRequiresUserGesture(false);

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, String url) {
                if (url.startsWith("https://wa.me/") || url.startsWith("https://t.me/") ||
                    url.startsWith("https://www.google.com/maps") || url.startsWith("https://maps.google.com") ||
                    url.startsWith("sms:") || url.startsWith("smsto:") || url.startsWith("tel:")) {
                    abrirUrlExterna(url);
                    return true;
                }
                return false;
            }
        });

        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onGeolocationPermissionsShowPrompt(String origin, GeolocationPermissions.Callback callback) {
                callback.invoke(origin, true, false);
            }
        });

        webView.addJavascriptInterface(new AndroidBridge(), "AndroidNative");
        setContentView(webView);

        sensorManager = (SensorManager) getSystemService(Context.SENSOR_SERVICE);
        if (sensorManager != null) {
            accelerometer = sensorManager.getDefaultSensor(Sensor.TYPE_ACCELEROMETER);
        }

        webView.loadUrl("file:///android_asset/app_android.html");
        verificarIntentSismoSegundoPlano(getIntent());
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        verificarIntentSismoSegundoPlano(intent);
    }

    private void verificarIntentSismoSegundoPlano(Intent intent) {
        if (intent == null || webView == null) return;
        if (intent.hasExtra("SISMO_SEGUNDO_PLANO_MAG")) {
            double mag = intent.getDoubleExtra("SISMO_SEGUNDO_PLANO_MAG", 5.6);
            double g = intent.getDoubleExtra("SISMO_SEGUNDO_PLANO_G", 0.44);
            webView.postDelayed(() -> webView.evaluateJavascript(
                "dispararDeteccionSismicaAutomaticaEnUbicacion(" + mag + ", " + g + ", 'Detectado en 2° Plano');",
                null
            ), 800L);
        }
    }

    private void iniciarServicioSegundoPlano() {
        try {
            Intent svc = new Intent(this, com.cayma.alertasos.service.SismoGuardianService.class);
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                startForegroundService(svc);
            } else {
                startService(svc);
            }
        } catch (Exception ignored) {}
    }

    private void solicitarPermisosTiempoReal() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            String[] perms = new String[]{
                Manifest.permission.ACCESS_FINE_LOCATION,
                Manifest.permission.ACCESS_COARSE_LOCATION,
                Manifest.permission.RECORD_AUDIO,
                Manifest.permission.SEND_SMS,
                Manifest.permission.CALL_PHONE,
                Manifest.permission.CAMERA
            };
            requestPermissions(perms, REQ_PERMISSIONS);
        }
    }

    private void abrirUrlExterna(String url) {
        try {
            Intent intent = new Intent(Intent.ACTION_VIEW, Uri.parse(url));
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(intent);
        } catch (Exception ignored) {}
    }

    public class AndroidBridge {
        @JavascriptInterface
        public void openExternalUrl(String url) {
            abrirUrlExterna(url);
        }

        @JavascriptInterface
        public void makeDirectPhoneCall(String numero) {
            runOnUiThread(() -> {
                String limpio = numero.replaceAll("[^0-9+]", "");
                try {
                    Intent callIntent = new Intent(Intent.ACTION_CALL, Uri.parse("tel:" + limpio));
                    callIntent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    startActivity(callIntent);
                } catch (Exception e) {
                    try {
                        Intent dialIntent = new Intent(Intent.ACTION_DIAL, Uri.parse("tel:" + limpio));
                        dialIntent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                        startActivity(dialIntent);
                    } catch (Exception ignored) {}
                }
            });
        }

        @JavascriptInterface
        public void speakVoiceAlert(String texto) {
            if (tts != null && ttsReady) {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.LOLLIPOP) {
                    tts.speak(texto, TextToSpeech.QUEUE_FLUSH, null, "sos_voice_prompt");
                } else {
                    tts.speak(texto, TextToSpeech.QUEUE_FLUSH, null);
                }
            }
        }

        @JavascriptInterface
        public void startVoiceListening() {
            runOnUiThread(() -> {
                try {
                    Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
                    intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
                    intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "es-PE");
                    intent.putExtra(RecognizerIntent.EXTRA_PROMPT, "¿Necesitas ayuda? Di SÍ para enviar alerta");
                    startActivityForResult(intent, REQ_VOICE_SPEECH);
                } catch (Exception ignored) {}
            });
        }

        @JavascriptInterface
        public void sendAutoSmsToContacts(String numerosCsv, String mensaje) {
            try {
                SmsManager sms = SmsManager.getDefault();
                String[] numeros = numerosCsv.split(",");
                ArrayList<String> partes = sms.divideMessage(mensaje);
                for (String num : numeros) {
                    String limpio = num.replaceAll("[^0-9+]", "");
                    if (limpio.length() >= 6) {
                        if (partes.size() > 1) {
                            sms.sendMultipartTextMessage(limpio, null, partes, null, null);
                        } else {
                            sms.sendTextMessage(limpio, null, mensaje, null, null);
                        }
                    }
                }
            } catch (Exception ignored) {}
        }

        @JavascriptInterface
        public void toggleMorseFlash() {
            if (morseActivo) {
                detenerMorse();
            } else {
                iniciarMorse();
            }
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQ_VOICE_SPEECH && resultCode == RESULT_OK && data != null) {
            ArrayList<String> matches = data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
            if (matches != null && !matches.isEmpty()) {
                String dicho = matches.get(0).replace("'", "").replace("\\\"", "");
                if (webView != null) {
                    webView.post(() -> webView.evaluateJavascript("procesarRespuestaVozAutomatica('" + dicho + "', 'VOZ NATIVA ANDROID');", null));
                }
            }
        }
    }

    private void iniciarMorse() {
        morseActivo = true;
        morseThread = new Thread(() -> {
            int[] patron = new int[]{180, 180, 180, 450, 450, 450, 180, 180, 180};
            CameraManager cm = (CameraManager) getSystemService(Context.CAMERA_SERVICE);
            String camId = null;
            try {
                if (cm != null && cm.getCameraIdList().length > 0) {
                    camId = cm.getCameraIdList()[0];
                }
            } catch (Exception ignored) {}

            ToneGenerator tone = null;
            try {
                tone = new ToneGenerator(AudioManager.STREAM_ALARM, 100);
            } catch (Exception ignored) {}

            try {
                while (morseActivo) {
                    for (int dur : patron) {
                        if (!morseActivo) break;
                        setLinterna(cm, camId, true);
                        if (tone != null) {
                            try { tone.startTone(ToneGenerator.TONE_CDMA_EMERGENCY_RINGBACK, dur); } catch (Exception ignored) {}
                        }
                        Thread.sleep(dur);
                        setLinterna(cm, camId, false);
                        Thread.sleep(200);
                    }
                    Thread.sleep(600);
                }
            } catch (InterruptedException ignored) {
            } finally {
                setLinterna(cm, camId, false);
                if (tone != null) {
                    try { tone.release(); } catch (Exception ignored) {}
                }
            }
        });
        morseThread.start();
    }

    private void setLinterna(CameraManager cm, String camId, boolean encender) {
        if (cm == null || camId == null) return;
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                cm.setTorchMode(camId, encender);
            }
        } catch (Exception ignored) {}
    }

    private void detenerMorse() {
        morseActivo = false;
        if (morseThread != null) {
            morseThread.interrupt();
            morseThread = null;
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (sensorManager != null && accelerometer != null) {
            sensorManager.registerListener(this, accelerometer, SensorManager.SENSOR_DELAY_NORMAL);
        }
    }

    @Override
    protected void onPause() {
        super.onPause();
        if (sensorManager != null) {
            sensorManager.unregisterListener(this);
        }
        detenerMorse();
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        if (tts != null) {
            tts.stop();
            tts.shutdown();
        }
    }

    @Override
    public void onSensorChanged(SensorEvent event) {
        if (event != null && event.sensor.getType() == Sensor.TYPE_ACCELEROMETER) {
            float x = event.values[0];
            float y = event.values[1];
            float z = event.values[2];
            double total = Math.sqrt(x * x + y * y + z * z);
            double delta = Math.abs(total - SensorManager.GRAVITY_EARTH);
            long ahora = System.currentTimeMillis();
            // Si el celular detecta una sacudida fuerte (> 7.5 m/s2), activa automaticamente el Asistente de Voz con Magnitud de Impacto
            if (delta > 7.5 && (ahora - ultimoSismoDetectadoMs) > 25000L && webView != null) {
                ultimoSismoDetectadoMs = ahora;
                double impactoG = Math.round((delta / 9.81) * 100.0) / 100.0;
                double richter = Math.min(7.8, Math.max(4.8, Math.round((4.5 + impactoG * 2.5) * 10.0) / 10.0));
                webView.post(() -> webView.evaluateJavascript(
                    "dispararDeteccionSismicaAutomaticaEnUbicacion(" + richter + ", " + impactoG + ", 'Acelerómetro GPS en tu Ubicación');",
                    null
                ));
            }
        }
    }

    @Override
    public void onAccuracyChanged(Sensor sensor, int accuracy) {}
}
""",
        encoding="utf-8"
    )

    (pkg_widget / "SosWidgetProvider.java").write_text(
        """package com.cayma.alertasos.widget;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.Context;
import android.content.Intent;
import android.widget.RemoteViews;
import com.cayma.alertasos.R;
import com.cayma.alertasos.ui.MainActivity;

public class SosWidgetProvider extends AppWidgetProvider {
    @Override
    public void onUpdate(Context context, AppWidgetManager appWidgetManager, int[] appWidgetIds) {
        for (int appWidgetId : appWidgetIds) {
            Intent intent = new Intent(context, MainActivity.class);
            intent.putExtra("ACTIVAR_SOS_INMEDIATO", true);
            intent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
            PendingIntent pendingIntent = PendingIntent.getActivity(
                context, 0, intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE
            );
            RemoteViews views = new RemoteViews(context.getPackageName(), R.layout.widget_sos);
            views.setOnClickPendingIntent(R.id.btn_widget_sos, pendingIntent);
            appWidgetManager.updateAppWidget(appWidgetId, views);
        }
    }
}
""",
        encoding="utf-8"
    )

    # 6. Compilar clases Java con javac (JDK 17)
    classes_dir = BUILD_DIR / "classes"
    classes_dir.mkdir(parents=True)
    java_files = list(gen_java_dir.rglob("*.java")) + list(src_java_dir.rglob("*.java"))
    run_cmd([
        JAVAC,
        "-encoding", "UTF-8",
        "--release", "11",
        "-cp", ANDROID_JAR,
        "-d", classes_dir,
        *java_files
    ])

    # 7. Convertir .class a classes.dex usando d8.jar
    dex_dir = BUILD_DIR / "dex"
    dex_dir.mkdir(parents=True)
    class_files = list(classes_dir.rglob("*.class"))
    run_cmd([
        JAVA, "-cp", D8_JAR,
        "com.android.tools.r8.D8",
        "--lib", ANDROID_JAR,
        "--min-api", "21",
        "--output", dex_dir,
        *class_files
    ])

    # 8. Reempaquetar APK garantizando que resources.arsc quede SIN COMPRIMIR (ZIP_STORED)
    repacked_apk = BUILD_DIR / "repacked.apk"
    with zipfile.ZipFile(unaligned_apk, "r") as zin:
        with zipfile.ZipFile(repacked_apk, "w") as zout:
            for item in zin.infolist():
                data = zin.read(item.filename)
                if item.filename == "resources.arsc":
                    info = zipfile.ZipInfo(item.filename)
                    info.compress_type = zipfile.ZIP_STORED
                    zout.writestr(info, data)
                else:
                    info = zipfile.ZipInfo(item.filename)
                    info.compress_type = zipfile.ZIP_DEFLATED
                    zout.writestr(info, data)
            dex_info = zipfile.ZipInfo("classes.dex")
            dex_info.compress_type = zipfile.ZIP_DEFLATED
            zout.writestr(dex_info, (dex_dir / "classes.dex").read_bytes())

    # 9. Alinear a 4 bytes y paginar (-p -f 4) con zipalign
    aligned_apk = BUILD_DIR / "aligned.apk"
    run_cmd([ZIPALIGN, "-p", "-f", "4", repacked_apk, aligned_apk])

    # 10. Generar keystore y firmar el APK con Esquemas v1 + v2 + v3
    keystore = BUILD_DIR / "debug.keystore"
    run_cmd([
        KEYTOOL, "-genkeypair",
        "-v", "-keystore", keystore,
        "-storepass", "android",
        "-alias", "androiddebugkey",
        "-keypass", "android",
        "-keyalg", "RSA",
        "-keysize", "2048",
        "-validity", "10000",
        "-dname", "CN=Android Debug,O=Android,C=US"
    ])

    apksigner_jar = BUILD_TOOLS / "lib" / "apksigner.jar"
    final_apk_root = ROOT / "AlertaCayma-Arequipa-SOS.apk"
    run_cmd([
        JAVA, "-jar", apksigner_jar,
        "sign",
        "--v1-signing-enabled", "true",
        "--v2-signing-enabled", "true",
        "--v3-signing-enabled", "true",
        "--ks", keystore,
        "--ks-pass", "pass:android",
        "--key-pass", "pass:android",
        "--out", final_apk_root,
        aligned_apk
    ])

    out_compose = ROOT / "android-app" / "app" / "build" / "outputs" / "apk" / "debug"
    out_legacy = ROOT / "android_app" / "app" / "build" / "outputs" / "apk" / "debug"
    out_compose.mkdir(parents=True, exist_ok=True)
    out_legacy.mkdir(parents=True, exist_ok=True)
    shutil.copy(final_apk_root, out_compose / "app-debug.apk")
    shutil.copy(final_apk_root, out_legacy / "app-debug.apk")

    shutil.rmtree(BUILD_DIR, ignore_errors=True)
    print(f"APK v2.4 COMPILADO Y FIRMADO EXITOSAMENTE: {final_apk_root} ({final_apk_root.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
