import os
import time
import logging
import mysql.connector
import pandas as pd
from dotenv import load_dotenv
from google.cloud import storage, bigquery

#Logging Ayarları
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - [%(levelname)s] - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)

load_dotenv(override=True)

#Ortam Değişkenlerinin ve sabit dosya/tablo adlarının tanımlanması

DB_HOST = os.getenv("DB_HOST")
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_NAME = os.getenv("DB_NAME")
DB_PORT = os.getenv("DB_PORT")

GCS_BUCKET_NAME = os.getenv("GCS_BUCKET_NAME")
GCP_PROJECT_ID = os.getenv("GCP_PROJECT_ID")
BQ_DATASET_NAME = os.getenv("BQ_DATASET_NAME") 

PARQUET_DOSYA = "bank_transactions.parquet"
HAM_TABLO = "transactions"
OZET_TABLO = "gunluk_sehir_ozeti"

def ortam_degiskenleri_dogrulama():
    gerekli = [DB_HOST,DB_USER, DB_PASSWORD, DB_NAME, DB_PORT, GCP_PROJECT_ID, GCS_BUCKET_NAME, BQ_DATASET_NAME]
    if not all(gerekli):
        raise ValueError("Gerekli değişkenlerden 1 veya fazlası eksik!")

def mysql_to_parquet():
    logging.info("1. Aşama: MYSQL veritabanından veriler çekiliyor...")
    connection = mysql.connector.connect(
        host = DB_HOST,
        user = DB_USER,
        password = DB_PASSWORD,
        port = DB_PORT,
        database = DB_NAME
    )

    try:
        df = pd.read_sql("SELECT * FROM bank_transactions", connection)
        logging.info(f"MySQL'den {len(df)} satır okundu.")
    finally:
        connection.close()

    #DataFrame'nin Snappy sıkıştırmalı Parquet Dosyasına Dönüştürülmesi
    df.to_parquet(PARQUET_DOSYA, engine="pyarrow", compression="snappy", index=False)
    boyut_mb = round((os.path.getsize(PARQUET_DOSYA)/(1000*1000)), 2)
    logging.info(f"Parquet dosyası oluşturuldu: {PARQUET_DOSYA} ({boyut_mb} MB)")

def gcs_yukle():
    logging.info("2. Aşama: Parquet Dosyası Google Cloud Storage'a (GCS) yükleniyor...")
    storage_client = storage.Client()
    bucket = storage_client.bucket(GCS_BUCKET_NAME)
    blob=bucket.blob(PARQUET_DOSYA)
    blob.upload_from_filename(PARQUET_DOSYA)
    logging.info(f"GCS yüklemesi tamamlandı: gs://{GCS_BUCKET_NAME}/{PARQUET_DOSYA}")

def bigquery_aktarimi():
    logging.info("3. Aşama: Google Cloud Storage (GCS) üzerindeki Parquet Dosyası BigQuery'ye aktarılıyor... ")
    bq_client = bigquery.Client()
    uri = f"gs://{GCS_BUCKET_NAME}/{PARQUET_DOSYA}"
    ham_tablo_id = f"{GCP_PROJECT_ID}.{BQ_DATASET_NAME}.{HAM_TABLO}"

    job_config = bigquery.LoadJobConfig(
        source_format = bigquery.SourceFormat.PARQUET,
        write_disposition = bigquery.WriteDisposition.WRITE_TRUNCATE
    )

    load_job = bq_client.load_table_from_uri(uri, ham_tablo_id, job_config=job_config)
    load_job.result()

    table = bq_client.get_table(ham_tablo_id)
    logging.info(f"BigQuery ham tablo güncellendi ({ham_tablo_id}): {table.num_rows} satır.")

def elt_donusumu():
    logging.info("4. Aşama: BigQuery üzerinde analitik özet tablosu oluşturuluyor...")
    bq_client = bigquery.Client()
    ham_tablo_id = f"{GCP_PROJECT_ID}.{BQ_DATASET_NAME}.{HAM_TABLO}"
    ozet_tablo_id = f"{GCP_PROJECT_ID}.{BQ_DATASET_NAME}.{OZET_TABLO}"

    transform_sql = f"""
        CREATE OR REPLACE TABLE `{ozet_tablo_id}` AS
        SELECT
            SAFE.PARSE_DATE('%d/%m/%y', TransactionDate) AS islem_tarihi,
            TRIM(CustLocation) AS sehir,
            COALESCE(CustGender, 'Bilinmiyor') AS cinsiyet,
            COUNT(id) AS islem_sayisi,
            ROUND(SUM(TransactionAmountINR), 2) AS toplam_tutar_inr,
            ROUND(AVG(TransactionAmountINR), 2) AS ortalama_tutar_inr
        FROM
            `{ham_tablo_id}`
        WHERE
            CustLocation IS NOT NULL
        GROUP BY 
            islem_tarihi, sehir, cinsiyet
        ORDER BY
            toplam_tutar_inr DESC;
    """
    query_job = bq_client.query(transform_sql)
    query_job.result()

    summary_table = bq_client.get_table(ozet_tablo_id)
    logging.info(f"Analitik özet tablosu güncellendi ({ozet_tablo_id}): {summary_table.num_rows} satır.")

def run_pipeline():
    baslangic = time.perf_counter()
    logging.info("=== Veri Mühendisliği Pipeline Akışı Başlatıldı ===")

    try:
        ortam_degiskenleri_dogrulama()
        mysql_to_parquet()
        gcs_yukle()
        bigquery_aktarimi()
        elt_donusumu()
        toplam_sure = round((time.perf_counter() - baslangic), 2)
        logging.info(f"=== Pipeline Başarıyla Çalıştırıldı (Toplam Süre: {toplam_sure} sn) ===")
    except Exception as hata:
        logging.error(f"Pipeline çalışırken hata oluştu: {hata}")
        raise

if __name__ == "__main__":
    run_pipeline()