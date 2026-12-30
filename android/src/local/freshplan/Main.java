package local.freshplan;
import android.app.Activity;
import android.os.*;
import android.content.*;
import android.net.Uri;
import android.provider.MediaStore;
import android.graphics.*;
import android.view.*;
import android.webkit.*;
import android.util.Base64;
import org.json.*;
import java.util.concurrent.*;
import java.io.*;
import java.net.*;
import java.security.MessageDigest;
import java.security.cert.*;
import javax.net.ssl.*;
import com.google.zxing.*;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;

public class Main extends Activity {
 WebView web;
 SharedPreferences prefs;
 ExecutorService pool=Executors.newFixedThreadPool(3);
 String home="https://freshplan.invalid/";
 int pending=-1;
 public void onCreate(Bundle b){
  super.onCreate(b);
  prefs=getSharedPreferences("private",MODE_PRIVATE);
  web=new WebView(this);
  setContentView(web);
  web.setOnApplyWindowInsetsListener((v,i)->{
   v.setPadding(i.getSystemWindowInsetLeft(),i.getSystemWindowInsetTop(),i.getSystemWindowInsetRight(),i.getSystemWindowInsetBottom());return i;
  });
  web.requestApplyInsets();
  WebSettings st=web.getSettings();
  st.setJavaScriptEnabled(true); st.setAllowFileAccess(false);st.setAllowContentAccess(false);
  web.addJavascriptInterface(new Bridge(),"FreshPhone");
  web.setWebViewClient(new WebViewClient(){
    public boolean shouldOverrideUrlLoading(WebView w,WebResourceRequest r){
      Uri uri=r.getUrl();
      if(r.isForMainFrame() && r.hasGesture() && "https".equals(uri.getScheme()) && !uri.toString().startsWith(home)){
       try{startActivity(new Intent(Intent.ACTION_VIEW,uri));}catch(Exception ignored){}
      }
      return true;
    }
    public WebResourceResponse shouldInterceptRequest(WebView w,WebResourceRequest r){
      String u=r.getUrl().toString();
      if(u.startsWith(home))try{
        String f=r.getUrl().getPath().substring(1);
        if(f.isEmpty())f="index.html";
        if(f.contains(".."))throw new IOException();
        String type=f.endsWith(".js")?"application/javascript":f.endsWith(".css")?"text/css":f.endsWith(".webp")?"image/webp":"text/html";
        return new WebResourceResponse(type,"UTF-8",getAssets().open(f));
      }catch(Exception ignored){}
      return new WebResourceResponse("text/plain","utf-8",null);
    }
  });
  web.loadUrl(home);
 }
 public void onBackPressed(){web.evaluateJavascript("(()=>{let b=document.querySelector('.close');if(b){b.click();return 1}return 0})()",v->{if("0".equals(v))moveTaskToBack(true);});}
 void reply(int id,boolean ok,String data){
  runOnUiThread(()->web.evaluateJavascript("window.freshResult("+id+","+ok+","+JSONObject.quote(data)+")",null));
 }
 class Bridge{
  @JavascriptInterface public boolean linked(){return prefs.contains("token");}
  @JavascriptInterface public void reset(){prefs.edit().clear().commit();}
  @JavascriptInterface public void call(int id,String path,String method,String body){
   if(path.startsWith("photo")||path.startsWith("qr")){
    runOnUiThread(()->{
     pending=id;
     try{
      boolean cam=path.endsWith("Camera");
      Intent it=cam?new Intent(MediaStore.ACTION_IMAGE_CAPTURE):new Intent(Intent.ACTION_GET_CONTENT).setType("image/*");
      if(cam){
       new File(getCacheDir(),"photo.jpg").delete();
       it.putExtra(MediaStore.EXTRA_OUTPUT,Shot.URI);
       it.setClipData(ClipData.newRawUri("FreshPlan",Shot.URI));
       it.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION|Intent.FLAG_GRANT_READ_URI_PERMISSION);
      }
      startActivityForResult(it,(cam?2:0)+(path.startsWith("qr")?1:0));
     }catch(Exception e){reply(id,false,"Не удалось открыть камеру или галерею");}
    });return;
   }
   pool.execute(()->{
    try{request(id,path,method,body);}
    catch(Exception e){reply(id,false,"Нет связи с ноутбуком. Проверьте Wi-Fi, адрес и запуск FreshPlan.");}
   });
  }
 }
 protected void onActivityResult(int code,int result,Intent data){
  super.onActivityResult(code,result,data);
  int id=pending;
  if(result!=RESULT_OK){reply(id,false,"Съёмка отменена");new File(getCacheDir(),"photo.jpg").delete();return;}
  pool.execute(()->{
   try{
    Uri uri=code>=2?Shot.URI:data.getData();
    Bitmap image=ImageDecoder.decodeBitmap(ImageDecoder.createSource(getContentResolver(),uri),(decoder,info,s)->{
      decoder.setAllocator(ImageDecoder.ALLOCATOR_SOFTWARE);
      int w=info.getSize().getWidth(),h=info.getSize().getHeight();
      double k=Math.min(1,1600.0/Math.max(w,h));
      decoder.setTargetSize((int)(w*k),(int)(h*k));
    });
    String text;
    if(code%2==1){
     int w=image.getWidth(),h=image.getHeight();int[] pix=new int[w*h];
     image.getPixels(pix,0,w,0,0,w,h);
     text=new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(new RGBLuminanceSource(w,h,pix)))).getText();
     if(!text.startsWith("FP1|"))throw new IOException();
    }else{
     ByteArrayOutputStream out=new ByteArrayOutputStream();image.compress(Bitmap.CompressFormat.JPEG,84,out);
     text=Base64.encodeToString(out.toByteArray(),Base64.NO_WRAP);
    }
    image.recycle();reply(id,true,JSONObject.quote(text));
   }catch(Exception e){reply(id,false,"Снимок не распознан. Попробуйте ещё раз с близкого расстояния.");}
   finally{new File(getCacheDir(),"photo.jpg").delete();}
  });
 }
 void request(int id,String path,String method,String body)throws Exception{
  boolean link=path.equals("auth/login");
  String ip=prefs.getString("ip",""),hash=prefs.getString("hash","");
  if(link){
    JSONObject obj=new JSONObject(body);
    String[] fields=obj.getString("qr").trim().split("[|]");
    if(fields.length!=4||!fields[0].equals("FP1")||!fields[1].matches("[0-9.]{7,15}")||!InetAddress.getByName(fields[1]).isSiteLocalAddress()||!fields[2].matches("[0-9a-f]{64}")){
      reply(id,false,"Нужен QR-код FreshPlan");return;
    }
    ip=fields[1];hash=fields[2];obj.remove("qr");obj.put("code",fields[3]);body=obj.toString();path="link";
  }
  if(ip.isEmpty()){reply(id,false,"Сначала подключите телефон");return;}
  final String pin=hash;
  SSLContext tls=SSLContext.getInstance("TLS");
  tls.init(null,new TrustManager[]{new X509TrustManager(){
   public X509Certificate[] getAcceptedIssuers(){return new X509Certificate[0];}
   public void checkClientTrusted(X509Certificate[] c,String a)throws CertificateException{throw new CertificateException();}
   public void checkServerTrusted(X509Certificate[] c,String a)throws CertificateException{
    try{
     c[0].checkValidity();StringBuilder b=new StringBuilder();
     for(byte v:MessageDigest.getInstance("SHA-256").digest(c[0].getEncoded()))b.append(String.format("%02x",v&255));
     if(!pin.equals(b.toString()))throw new CertificateException();
    }catch(Exception e){throw new CertificateException(e);}
   }
  }},null);
  final String host=ip;
  HttpsURLConnection c=(HttpsURLConnection)new URL("https://"+ip+":8443/api/"+path).openConnection();
  c.setSSLSocketFactory(tls.getSocketFactory());c.setHostnameVerifier((name,s)->host.equals(name));
  c.setConnectTimeout(9000);c.setReadTimeout(330000);c.setInstanceFollowRedirects(false);
  c.setRequestMethod(method);c.setRequestProperty("Content-Type","application/json");
  if(!link)c.setRequestProperty("Authorization","Bearer "+prefs.getString("token",""));
  try{
   if(!method.equals("GET")){
    c.setDoOutput(true);try(OutputStream o=c.getOutputStream()){o.write(body.getBytes("UTF-8"));}
   }
   int status=c.getResponseCode();
   if(status==401&&!link)prefs.edit().clear().commit();
   try(InputStream input=status>=400?c.getErrorStream():c.getInputStream()){
    ByteArrayOutputStream o=new ByteArrayOutputStream();byte[] buf=new byte[16384];int n;
    while((n=input.read(buf))!=-1)o.write(buf,0,n);
    String data=o.toString("UTF-8");
    if(status>=400){reply(id,false,new JSONObject(data).optString("detail","Ошибка сервера"));return;}
    if(link){prefs.edit().putString("ip",ip).putString("hash",hash).putString("token",new JSONObject(data).getString("token")).commit();data="true";}
    if(path.equals("logout"))prefs.edit().clear().commit();
    reply(id,true,data);
   }
  }finally{c.disconnect();}
 }
}
