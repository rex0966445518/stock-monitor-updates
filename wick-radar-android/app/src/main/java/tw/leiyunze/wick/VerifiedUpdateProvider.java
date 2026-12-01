package tw.leiyunze.wick;
import android.content.*;
import android.database.*;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import java.io.*;
public class VerifiedUpdateProvider extends ContentProvider{
 public boolean onCreate(){return true;}
 private File file(Uri uri)throws FileNotFoundException{
  if(uri.getPathSegments().size()!=1)throw new FileNotFoundException();
  String name=uri.getLastPathSegment();if(name==null||!name.matches("WickRadar-[0-9]+\\.apk"))throw new FileNotFoundException();
  File f=new File(new File(getContext().getCacheDir(),"verified-updates"),name);if(!f.isFile())throw new FileNotFoundException();return f;
 }
 @Override public ParcelFileDescriptor openFile(Uri uri,String mode)throws FileNotFoundException{if(!"r".equals(mode))throw new FileNotFoundException();return ParcelFileDescriptor.open(file(uri),ParcelFileDescriptor.MODE_READ_ONLY);}
 public String getType(Uri uri){return "application/vnd.android.package-archive";}
 public Cursor query(Uri uri,String[] projection,String selection,String[] args,String sort){try{File f=file(uri);String[] cols=projection==null?new String[]{OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE}:projection;MatrixCursor c=new MatrixCursor(cols);Object[] values=new Object[cols.length];for(int i=0;i<cols.length;i++)values[i]=OpenableColumns.DISPLAY_NAME.equals(cols[i])?f.getName():OpenableColumns.SIZE.equals(cols[i])?f.length():null;c.addRow(values);return c;}catch(FileNotFoundException e){return null;}}
 public Uri insert(Uri u,ContentValues v){throw new UnsupportedOperationException();}
 public int update(Uri u,ContentValues v,String s,String[] args){throw new UnsupportedOperationException();}
 public int delete(Uri u,String s,String[] args){throw new UnsupportedOperationException();}
}
