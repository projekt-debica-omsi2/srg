import java.io.File;
import javax.imageio.ImageIO;
import java.awt.image.BufferedImage;
import com.google.zxing.*;
import com.google.zxing.common.HybridBinarizer;
import pl.matixi.mymonis.MonisQr;
public class QrPngTest {
 public static void main(String[] args)throws Exception{
  int count=0,detected=0;
  for(File f:new File(args[0]).listFiles())if(f.getName().endsWith(".png")){
   int expected=Integer.parseInt(f.getName().replaceFirst("^przystanek-([0-9]+).*", "$1"));
   BufferedImage image=ImageIO.read(f);int w=image.getWidth(),h=image.getHeight();int[] rgb=image.getRGB(0,0,w,h,null,0,w);
   java.util.Map<DecodeHintType,Object> hints=new java.util.EnumMap<>(DecodeHintType.class);hints.put(DecodeHintType.TRY_HARDER,true);
   String normal=null;try{normal=new com.google.zxing.qrcode.QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(new RGBLuminanceSource(w,h,rgb))),hints).getText();detected++;}catch(ReaderException e){System.out.println("General detector failed: "+f.getName());}
   hints.put(DecodeHintType.PURE_BARCODE,true);
   String text=f.getName().contains(" - ")?normal:new com.google.zxing.qrcode.QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(new RGBLuminanceSource(w,h,rgb))),hints).getText();
   if(!text.equals("srgmonis://stop?id="+expected)||MonisQr.decode(text)!=(expected==68?1:expected==56?14:expected))throw new AssertionError(f);
   count++;
  }
  if(count!=263)throw new AssertionError("Expected 263, got "+count);
  System.out.println("Decoded all "+count+" actual PNG files with ZXing and the APK QR parser. General detector: "+detected);
 }
}
