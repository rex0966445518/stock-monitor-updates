package tw.ray.stocktraining;
import android.content.*;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import java.io.*;

public class UpdateFileProvider extends ContentProvider {
 private File file(Uri u)throws FileNotFoundException{
  if(getContext()==null||!("/update.apk".equals(u.getPath()))||!(getContext().getPackageName()+".updates").equals(u.getAuthority()))throw new FileNotFoundException();
  File f=new File(new File(getContext().getCacheDir(),"updates"),"update.apk");if(!f.isFile())throw new FileNotFoundException();return f;
 }
 @Override public boolean onCreate(){return true;}
 @Override public String getType(Uri u){return "application/vnd.android.package-archive";}
 @Override public ParcelFileDescriptor openFile(Uri u,String mode)throws FileNotFoundException{if(!"r".equals(mode))throw new FileNotFoundException();return ParcelFileDescriptor.open(file(u),ParcelFileDescriptor.MODE_READ_ONLY);}
 @Override public Cursor query(Uri u,String[] projection,String selection,String[] args,String sort){try{File f=file(u);String[] cols=projection==null?new String[]{OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE}:projection;MatrixCursor m=new MatrixCursor(cols);Object[] row=new Object[cols.length];for(int i=0;i<cols.length;i++)row[i]=OpenableColumns.DISPLAY_NAME.equals(cols[i])?"update.apk":OpenableColumns.SIZE.equals(cols[i])?f.length():null;m.addRow(row);return m;}catch(FileNotFoundException e){return null;}}
 @Override public Uri insert(Uri u,ContentValues v){throw new UnsupportedOperationException();}
 @Override public int update(Uri u,ContentValues v,String s,String[] a){throw new UnsupportedOperationException();}
 @Override public int delete(Uri u,String s,String[] a){throw new UnsupportedOperationException();}
}
