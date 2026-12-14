# OtelAgent Çoklu Etiketleme Kılavuzu (v2)

## 1. Atomik Bölme Kuralı
- Tek bir yorum birden fazla konu/duygu içeriyorsa HER konu için ayrı `(Departman, Duygu)` etiketi verilir.
- Örnek: "Girişte güzel karşılandık, odamız çok güzeldi, temizlik çok iyi."
  -> Personel:Olumlu; Konfor:Olumlu; Temizlik:Olumlu
- Örnek: "Aquapark güzel ama havuzlar kokuyor."
  -> Tesis & Eğlence:Olumlu; Temizlik:Olumsuz
- Sadece giriş/selamlama cümlesi içeren, somut görüş barındırmayan metinler etiketlenmez (`YOK`).

## 2. Sabit 8 Departman ve Çakışma Kuralları
1. **Temizlik**: Oda, banyo, tuvalet, ortak alan, havuz suyu ve restoran masa/tabak hijyeni; koku, pislik, böcek, leke beyanları. *(Çakışma kuralı: "havuz kokuyor" veya "masa kirli" her zaman Temizlik'tir.)*
2. **Yemek**: Yiyecek VE içeceklerin lezzeti, çeşitliliği, sıcaklığı, tazeliği, alkol/içecek içeriği ve bar içecek kalitesi. *(Çakışma kuralı: "sadece gazlı içecek ve düşük alkollü bira vardı" -> Yemek.)*
3. **Personel**: Çalışanların (garson, resepsiyonist, güvenlik, cankurtaran, temizlik ekibi) tutumu, üslubu, güler yüzü, ilgisi veya kabalığı.
4. **Hizmet/Operasyon**: Check-in/check-out süreci, rezervasyon/oda teslim uyuşmazlığı, restoran/bar kuyruğu, servis hızı, karton bardak/servis standardı, arızaya müdahale hızı ve genel yönetim/koordinasyon.
5. **Konfor**: YALNIZCA oda içi fiziksel rahatlık (yatak, yastık, klima, ses yalıtımı, oda büyüklüğü, banyo/oda donanımı). *(Çakışma kuralı: Havuz, kaydırak ve şezlong ASLA Konfor değildir.)*
6. **Tesis & Eğlence**: Havuzlar (boyut, kalabalık, ısıtma, yeterlilik), aquapark/kaydıraklar, şezlong kapasitesi, plaj/sahil olanakları, animasyon, canlı müzik, çocuk kulübü.
7. **Konum**: Otelin şehir merkezine, plaja, havaalanına veya çevreye uzaklığı ve ulaşım kolaylığı.
8. **Fiyat/Değer**: Fiyat-performans dengesi, her şey dahil kapsamında beklenen hizmetlerden ekstra ücret istenmesi.

## 3. Duygu Etiketleri
- **Olumlu**: Memnuniyet, övgü veya tavsiye içeren beyan.
- **Olumsuz**: Şikayet, eksiklik veya memnuniyetsizlik içeren beyan.
