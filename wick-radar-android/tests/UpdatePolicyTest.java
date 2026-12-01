package tw.leiyunze.wick;
import java.util.*;
class UpdatePolicyTest{
 public static void main(String[] args){
 String h="a".repeat(64);String p=UpdatePolicy.PACKAGE;
 check(UpdatePolicy.validManifest(p,212,213,h,100));check(!UpdatePolicy.validManifest(p,212,212,h,100));check(!UpdatePolicy.validManifest(p,212,211,h,100));check(!UpdatePolicy.validManifest("other",212,213,h,100));check(!UpdatePolicy.validManifest(p,212,213,"bad",100));check(!UpdatePolicy.validManifest(p,212,213,h,0));check(!UpdatePolicy.validManifest(p,212,213,h,104857601));
 check(UpdatePolicy.sameSigner(Set.of("a"),Set.of("a")));check(!UpdatePolicy.sameSigner(Set.of("a"),Set.of("b")));check(!UpdatePolicy.sameSigner(Set.of(),Set.of()));check(!UpdatePolicy.sameSigner(Set.of("a"),Set.of("a","b")));
 check(UpdatePolicy.allowedHost("github.com"));check(UpdatePolicy.allowedHost("release-assets.githubusercontent.com"));check(!UpdatePolicy.allowedHost("github.com.example.org"));
 System.out.println("14 updater manifest, signer and host policy assertions passed");
 }
 static void check(boolean ok){if(!ok)throw new AssertionError();}
}
