mkdir -p /tmp/oss-inventory-exporter /tmp/oss-inventory-exporter-cache /tmp/oss-inventory-exporter/oss_inventory_scanner/

cp oss_inventory_exporter/oss-inventory-exporter.py /tmp/oss-inventory-exporter/
cp -r oss_inventory_scanner/*.py /tmp/oss-inventory-exporter/oss_inventory_scanner/

python3 /tmp/oss-inventory-exporter/oss-inventory-exporter.py \
  --bind-ip 0.0.0.0 \
  --port 9118 \
  --scheme http \
  --scan-interval 86400 \
  --cache-csv /tmp/oss-inventory-exporter-cache/oss-inventory.csv \
  --cache-prom /tmp/oss-inventory-exporter-cache/oss-inventory.prom
