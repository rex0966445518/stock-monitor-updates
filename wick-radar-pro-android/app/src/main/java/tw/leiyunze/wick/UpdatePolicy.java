package tw.leiyunze.wick;
import java.util.*;
final class UpdatePolicy {
 static final String PACKAGE="tw.leiyunze.wick.pro";
 static boolean validManifest(String pkg,long installed,long next,String digest,long size){
  return PACKAGE.equals(pkg)&&installed>=0&&next>installed&&digest!=null&&digest.matches("[0-9a-fA-F]{64}")&&size>0&&size<=100L*1024*1024;
 }
 static boolean sameSigner(Set<String> current,Set<String> proposed){return current!=null&&proposed!=null&&!current.isEmpty()&&current.equals(proposed);}
 static boolean allowedHost(String host){return "github.com".equals(host)||"release-assets.githubusercontent.com".equals(host)||"objects.githubusercontent.com".equals(host);}
 private UpdatePolicy(){}
}
