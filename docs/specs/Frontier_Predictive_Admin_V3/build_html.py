from pathlib import Path
p=Path('/mnt/data/frontier-predictive-admin-v3')
react=Path('/opt/pyvenv/lib/python3.13/site-packages/nbclassic/static/components/react/umd/react.production.min.js').read_text()
react_dom=Path('/opt/pyvenv/lib/python3.13/site-packages/nbclassic/static/components/react-dom/umd/react-dom.production.min.js').read_text()
css=(p/'src/styles.css').read_text()
js=(p/'src/app.compiled.js').read_text()
html='''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"/>
<title>Frontier Finance — Predictive Intelligence Admin 3.0 | Interactive React Reference</title>
<meta name="description" content="Offline interactive React concept prototype for Frontier Finance Predictive Intelligence Admin with thresholds, AutoGluon pre-test protocol, overfitting and bias, driver lineage and verified external-dataset discovery."/>
<style>'''+css+'''</style>
</head>
<body>
<div id="root"></div>
<!-- React v16.0.0 & ReactDOM v16.0.1 UMD (MIT) bundled for OFFLINE interactive design reference only. The production Frontier Finance application must use its own current Next.js/React versions. -->
<script>'''+react+'''</script>
<script>'''+react_dom+'''</script>
<script>'''+js+'''</script>
</body></html>
'''
(p/'Frontier_Predictive_Intelligence_Admin_React_Reference.html').write_text(html)
print('Wrote HTML',len(html.encode()),'bytes')
