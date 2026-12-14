package mx.ferrogestion.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Bundle;
import android.text.InputType;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.Toast;

import java.util.regex.Pattern;

/** Muestra FerroGestión, que corre en una computadora de la misma red local. */
public class MainActivity extends Activity {

    // Solo direcciones de red local, con puerto
    private static final Pattern DIRECCION = Pattern.compile(
            "(10(\\.\\d{1,3}){3}|192\\.168(\\.\\d{1,3}){2}|172\\.(1[6-9]|2\\d|3[01])(\\.\\d{1,3}){2}):\\d{2,5}");

    private WebView web;
    private SharedPreferences preferencias;
    private boolean preguntando;

    @Override
    protected void onCreate(Bundle estado) {
        super.onCreate(estado);
        preferencias = getSharedPreferences("ferro", MODE_PRIVATE);

        web = new WebView(this);
        WebSettings ajustes = web.getSettings();
        ajustes.setJavaScriptEnabled(true);
        ajustes.setDomStorageEnabled(true);
        ajustes.setAllowFileAccess(false);
        ajustes.setAllowContentAccess(false);
        web.setWebChromeClient(new WebChromeClient());
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView vista, WebResourceRequest peticion) {
                return !esDelServidor(peticion.getUrl());   // no se navega fuera del programa
            }

            @Override
            public void onReceivedError(WebView vista, WebResourceRequest peticion, WebResourceError error) {
                if (peticion.isForMainFrame()) {
                    pedirDireccion("No hay conexión con la computadora.");
                }
            }
        });
        web.setDownloadListener((url, agente, disposicion, tipo, largo) ->
                Toast.makeText(this, "Las descargas se hacen desde la computadora.", Toast.LENGTH_LONG).show());
        setContentView(web);

        if (direccion().isEmpty()) {
            pedirDireccion("");
        } else {
            abrir();
        }
    }

    private String direccion() {
        return preferencias.getString("direccion", "");
    }

    private boolean esDelServidor(Uri uri) {
        return "http".equals(uri.getScheme()) && direccion().equals(uri.getAuthority());
    }

    private void abrir() {
        web.loadUrl("http://" + direccion() + "/");
    }

    private void pedirDireccion(String aviso) {
        if (preguntando) {
            return;
        }
        preguntando = true;
        EditText campo = new EditText(this);
        campo.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        campo.setHint("192.168.1.20:8000");
        campo.setText(direccion());
        new AlertDialog.Builder(this)
                .setTitle("Dirección de FerroGestión")
                .setMessage((aviso + " Escribe la dirección que muestra la computadora.").trim())
                .setView(campo)
                .setCancelable(false)
                .setPositiveButton("Conectar", (dialogo, boton) -> {
                    preguntando = false;
                    String valor = campo.getText().toString().trim()
                            .replaceFirst("^http://", "").replaceFirst("/+$", "");
                    if (!DIRECCION.matcher(valor).matches()) {
                        pedirDireccion("Esa dirección no es válida.");
                        return;
                    }
                    preferencias.edit().putString("direccion", valor).apply();
                    abrir();
                })
                .show();
    }
}
