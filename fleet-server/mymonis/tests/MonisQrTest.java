import pl.matixi.mymonis.MonisQr;
public class MonisQrTest {
 public static void main(String[] args){
  String[] good={"srgmonis://stop?id=1","srgmonis://stop?id=111","http://matixi.pl:8790/mymonis/?screen=stop&id=68","https://matixi.pl/monis/?id=56&screen=stop"};int[] ids={1,111,1,14};
  for(int i=0;i<good.length;i++)if(MonisQr.decode(good[i])!=ids[i])throw new AssertionError(good[i]);
  for(String s:new String[]{"","id=1","srgmonis://stop?id=-1","srgmonis://stop?id=0","srgmonis://stop?id=1&id=2","https://evil.example/monis/?screen=stop&id=1","http://matixi.pl/monis/?id=1","srgmonis://stop?id=9999999999999"})if(MonisQr.decode(s)!=-1)throw new AssertionError(s);
  System.out.println("QR: 12 przypadków OK");
 }
}
