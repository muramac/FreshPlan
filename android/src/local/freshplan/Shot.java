package local.freshplan;
import android.content.*;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.database.*;
import android.provider.OpenableColumns;
import java.io.*;
public class Shot extends ContentProvider{
 static final Uri URI=Uri.parse("content://local.freshplan.camera/photo.jpg");
 public boolean onCreate(){return true;}
 public String getType(Uri u){return "image/jpeg";}
 public ParcelFileDescriptor openFile(Uri u,String mode)throws FileNotFoundException{
  if(!URI.equals(u))throw new FileNotFoundException();
  return ParcelFileDescriptor.open(new File(getContext().getCacheDir(),"photo.jpg"),ParcelFileDescriptor.parseMode(mode));
 }
 public Cursor query(Uri u,String[] p,String w,String[] args,String sort){
  MatrixCursor c=new MatrixCursor(new String[]{OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE});
  c.addRow(new Object[]{"photo.jpg",new File(getContext().getCacheDir(),"photo.jpg").length()});return c;
 }
 public Uri insert(Uri u,ContentValues v){return null;}
 public int delete(Uri u,String s,String[] a){return 0;}
 public int update(Uri u,ContentValues v,String s,String[] a){return 0;}
}
