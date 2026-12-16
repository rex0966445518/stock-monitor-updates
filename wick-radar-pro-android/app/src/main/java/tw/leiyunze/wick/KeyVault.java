package tw.leiyunze.wick;
import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import java.security.KeyStore;
import java.nio.charset.StandardCharsets;
import javax.crypto.*;
import javax.crypto.spec.GCMParameterSpec;
final class KeyVault {
 private static final String ALIAS="wick-radar-fugle-aes-v1",PREF="wick-radar-secret-v1";
 private static SharedPreferences prefs(Context c){return c.getSharedPreferences(PREF,Context.MODE_PRIVATE);}
 private static KeyStore store() throws Exception {KeyStore ks=KeyStore.getInstance("AndroidKeyStore");ks.load(null);return ks;}
 private static SecretKey key(boolean create) throws Exception{
  KeyStore ks=store();if(ks.containsAlias(ALIAS))return (SecretKey)ks.getKey(ALIAS,null);
  if(!create)throw new IllegalStateException("missing key");
  KeyGenerator g=KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES,"AndroidKeyStore");
  g.init(new KeyGenParameterSpec.Builder(ALIAS,KeyProperties.PURPOSE_ENCRYPT|KeyProperties.PURPOSE_DECRYPT).setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).setKeySize(256).build());return g.generateKey();
 }
 static synchronized void save(Context c,String value)throws Exception{
  if(value==null||value.trim().isEmpty()||value.length()>2048)throw new IllegalArgumentException("invalid key");
  Cipher cipher=Cipher.getInstance("AES/GCM/NoPadding");cipher.init(Cipher.ENCRYPT_MODE,key(true));
  byte[] encrypted=cipher.doFinal(value.getBytes(StandardCharsets.UTF_8));
  if(!prefs(c).edit().putString("iv",Base64.encodeToString(cipher.getIV(),Base64.NO_WRAP)).putString("ciphertext",Base64.encodeToString(encrypted,Base64.NO_WRAP)).commit())throw new IllegalStateException("write failed");
 }
 static synchronized String load(Context c)throws Exception{
  SharedPreferences p=prefs(c);String iv=p.getString("iv",null),ct=p.getString("ciphertext",null);
  if(iv==null&&ct==null)return "";if(iv==null||ct==null)throw new IllegalStateException("incomplete record");
  Cipher cipher=Cipher.getInstance("AES/GCM/NoPadding");cipher.init(Cipher.DECRYPT_MODE,key(false),new GCMParameterSpec(128,Base64.decode(iv,Base64.NO_WRAP)));
  return new String(cipher.doFinal(Base64.decode(ct,Base64.NO_WRAP)),StandardCharsets.UTF_8);
 }
 static synchronized void clear(Context c)throws Exception{
  if(!prefs(c).edit().clear().commit())throw new IllegalStateException("clear failed");
  KeyStore ks=store();if(ks.containsAlias(ALIAS))ks.deleteEntry(ALIAS);
 }
 private KeyVault(){}
}
