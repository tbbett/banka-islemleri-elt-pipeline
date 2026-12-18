# Banka İşlemleri ELT Veri Boru Hattı

Yerel bir ilişkisel veritabanından (**MySQL**) başlayarak bulut veri gölüne (**Google Cloud Storage**), analitik veri ambarına (**Google BigQuery**) ve iş zekâsı katmanına (**Power BI**) uzanan uçtan uca bir **ELT** veri mühendisliği projesidir.

Proje kapsamında 1 milyondan fazla banka işlem kaydı parça parça (chunked) işlenerek canlı veri akışı simüle edilmiş; ayrıca büyük veri mimarilerinde **CSV** ile **Apache Parquet** formatlarının depolama boyutu, bulut aktarım süresi ve BigQuery sorgu maliyeti açısından farkları deneysel olarak ölçülmüştür.

## Mimari Akış

1. **Kaynak Veri (OLTP):** Kaggle üzerindeki *Bank Customer Segmentation* veri seti (`bank_transactions.csv`, 1.048.567 satır, 9 sütun) bellek dostu olması için 50.000 satırlık 21 parça halinde yerel MySQL veritabanına yüklenir.
2. **Çıkarma ve Format Dönüşümü (Extract):** Veriler MySQL'den okunur ve `pyarrow` motoru ile **Snappy** sıkıştırmalı `bank_transactions.parquet` dosyasına dönüştürülür.
3. **Veri Gölü (Data Lake):** Parquet dosyası Google Cloud Storage (GCS) üzerindeki bir bucket'a yüklenir.
4. **Veri Ambarı (Load & Transform):** Ham veri GCS'den BigQuery `transactions` tablosuna aktarılır; şema/veri sağlığı kontrolünden sonra SQL ile temizlenip toplulaştırılarak 105.128 satırlık `gunluk_sehir_ozeti` analitik özet tablosu oluşturulur.
5. **Görselleştirme (BI):** Power BI, `gunluk_sehir_ozeti` tablosuna **Import** modu ile bağlanarak ek bulut sorgu maliyeti oluşturmadan etkileşimli raporlama sağlar.

## CSV vs. Apache Parquet Kıyaslaması

BigQuery üzerinde GCS dosyalarını doğrudan okuyan harici (external) tablolarla `SELECT CustLocation, AVG(CustAccountBalance) ... GROUP BY CustLocation` sorgusu çalıştırıldığında elde edilen sonuçlar:

| Metrik | CSV | Parquet (Snappy) | İyileşme |
| :--- | :---: | :---: | :---: |
| Yerel dosya boyutu | 67,56 MB | 30,43 MB | **%55 daha küçük** |
| GCS yükleme süresi | 39,89 sn | 17,57 sn | **%56 daha hızlı** |
| BigQuery'de taranan veri | 67,56 MB | 18,97 MB | **%71,9 daha az veri** |

## Power BI Raporu ve Temel Bulgular

![Power BI Banka İşlemleri Raporu](powerbi_screenshot.png)

* **Toplam işlem hacmi:** 1,65 milyar INR (1.048.567 işlem; Power BI kartında `1 M` olarak yuvarlanmış görünür).
* **Ortalama işlem tutarı:** `1,41 B` INR *(Not: Bu değer `gunluk_sehir_ozeti` tablosundaki günlük şehir-cinsiyet ortalamalarının ağırlıksız ortalamasıdır; toplam hacmin işlem sayısına bölünmesiyle elde edilen işlem bazlı ağırlıklı ortalama yaklaşık `1,57 B` INR'dir.)*
* **En yüksek hacimli şehirler:** Mumbai (103.596 işlem, 179,69 milyon INR), New Delhi (84.928 işlem, 160,71 milyon INR) ve Bangalore (81.555 işlem, 118,42 milyon INR).
* **Cinsiyet dağılımı (hacme göre):** Erkek (`M`) %71,58, Kadın (`F`) %28,28, `Bilinmiyor` ve ham veride açıklaması yer almayan `T` kategorisi toplam %0,14. *(Boş `CustGender` değerleri SQL aşamasında `COALESCE` ile `Bilinmiyor` olarak etiketlenmiştir.)*
* **Tarihsel eğilim:** Ağustos 2016 ile Eylül 2016 ortası arasında günlük 30–47 milyon INR bandında seyreden işlem hacmi, Eylül sonundan itibaren düşüşe geçip Ekim 2016 döneminde en düşük seviyelerine inmiştir.
* **Veri kalitesi notu:** `CustomerDOB` sütununda `1/1/1800` gibi gerçek dışı değerler ve iki haneli yıl belirsizliği (`12/12/50`) bulunduğu için bu sütun analiz dışında bırakılmıştır.

## Dosya Yapısı

* `main.ipynb` — Veri keşfinden MySQL yüklemeye, BigQuery doğrulama/dönüşümüne, CSV vs. Parquet testine ve geçici kaynak temizliğine kadar 13 kod hücresinden oluşan modüler çalışma defteri.
* `pipeline.py` — MySQL → Parquet → GCS → BigQuery (ham tablo + analitik özet tablo) akışını tek seferde çalıştıran log destekli ELT veri boru hattı.
* `powerbi_screenshot.png` — Power BI etkileşimli dashboard ekran görüntüsü.
* `requirements.txt` — Gerekli Python paketleri.
* `.env.example` — Ortam değişkenleri şablonu (gerçek şifre ve kimlik bilgileri içermez).
* `.gitignore` — Gizli anahtarlar, veri dosyaları ve geçici klasörler için Git hariç tutma kuralları.

## Kurulum ve Çalıştırma

1. Bu depoyu bilgisayarınıza indirin ve proje klasöründe bir terminal açın.
2. Gerekli Python kütüphanelerini kurun:
   ```bash
   pip install -r requirements.txt
   ```
3. Kaggle'dan [Bank Customer Segmentation (1M+ Transactions)](https://www.kaggle.com/datasets/shivamb/bank-customer-segmentation/data) veri setini indirip `bank_transactions.csv` adıyla proje klasörüne yerleştirin.
4. `.env.example` dosyasını `.env` olarak kopyalayın ve kendi MySQL ile Google Cloud (`GCP_PROJECT_ID`, `GCS_BUCKET_NAME`, `BQ_DATASET_NAME`) bilgilerinizi doldurun. Google Cloud servis hesabı anahtarı (`.json`) kullanıyorsanız dosya yolunu `GOOGLE_APPLICATION_CREDENTIALS` olarak tanımlayın.
5. Google Cloud üzerinde bir Cloud Storage bucket'ı ve BigQuery dataset'i oluşturup hesabınıza gerekli yazma/sorgulama yetkilerini verin.
6. Adım adım inceleme ve kıyaslama için `main.ipynb` defterini çalıştırın; sonraki tam çalıştırmalarda doğrudan `pipeline.py` dosyasını kullanın:
   ```bash
   python pipeline.py
   ```

## Kullanılan Teknolojiler

Python (`pandas`, `mysql-connector-python`, `python-dotenv`, `pyarrow`, `google-cloud-storage`, `google-cloud-bigquery`), MySQL, Apache Parquet (Snappy), Google Cloud Storage, Google BigQuery SQL, Microsoft Power BI.

## Veri Kaynağı

Bansal, S. — *Bank Customer Segmentation (1M+ Transactions)*, Kaggle: https://www.kaggle.com/datasets/shivamb/bank-customer-segmentation/data
