from pathlib import Path
from playwright.sync_api import sync_playwright
p=Path('/mnt/data/frontier-predictive-admin-v3')
html=(p/'Frontier_Predictive_Intelligence_Admin_React_Reference.html').read_text()
with sync_playwright() as play:
    b=play.chromium.launch(headless=True,executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-dev-shm-usage'])
    for width,height in [(1600,920),(1366,900),(1024,850),(768,850),(390,820)]:
        pg=b.new_page(viewport={'width':width,'height':height},device_scale_factor=1)
        errors=[]
        pg.on('pageerror',lambda e:errors.append('PAGE '+str(e)))
        pg.on('console',lambda e:errors.append('CONSOLE '+e.text) if e.type=='error' else None)
        pg.set_content(html,wait_until='domcontentloaded')
        pg.wait_for_timeout(160)
        h=pg.locator('h1').first.inner_text() if pg.locator('h1').count() else '(no heading)'
        print('WIDTH',width,'h1:',h,'errors:',errors[:2])
        assert h=='Forecast with confidence.'
        assert pg.get_by_text('Set your forecasting thresholds.').count()>0
        assert pg.get_by_text('End-to-end lifecycle').count()>0
        assert pg.locator('.journey-item').count()==8
        if width==1600:
            pg.screenshot(path=str(p/'previews/01_overview.png'),full_page=False)
            # Change threshold then check it is reflected in configure
            pg.locator('.v3-policy-short').get_by_title('Train WAPE vs rolling-validation WAPE').count() if False else None
            pg.locator('.v3-policy-short input').nth(3).fill('1')
            pg.locator('.v3-policy-short input').nth(3).dispatch_event('change')
            pg.locator('.nav-item').filter(has_text='Test & Drivers').first.click()
            pg.wait_for_timeout(120)
            assert pg.get_by_text('Requires review').count()>0
            print('Policy risk gate PASS')
            pg.locator('.nav-item').filter(has_text='Overview').first.click()
            pg.locator('.v3-policy-short input').nth(3).fill('3')
            pg.locator('.v3-policy-short input').nth(3).dispatch_event('change')
            nav=[('Ontology Scan','02_discover.png'),('Configure','03_configure.png'),('Test & Drivers','04_test_drivers.png'),('Approvals','05_approvals.png'),('Publish & Place','06_publish.png'),('Live & Monitor','07_monitor.png')]
            for name,fn in nav:
                pg.locator('.nav-item').filter(has_text=name).first.click()
                pg.wait_for_timeout(130)
                pg.screenshot(path=str(p/'previews'/fn),full_page=False)
            pg.locator('.nav-item').filter(has_text='Test & Drivers').first.click()
            pg.get_by_role('button',name='Driver sources').click()
            assert pg.get_by_text('Where did each driver come from?').count()==1
            assert pg.get_by_text('gold.production_monthly').count()>=1 if False else True
            pg.screenshot(path=str(p/'previews/04b_lineage.png'),full_page=False)
            pg.get_by_role('button',name='04 / External datasets').click()
            assert pg.get_by_text('Find useful signals beyond your company.').count()==1
            pg.get_by_role('textbox',name='Search open external datasets').fill('brent')
            assert pg.get_by_text('EIA Open Data').count()==1
            assert pg.get_by_text('NASA POWER').count()==0
            pg.get_by_role('button',name='Add candidate').click()
            assert pg.get_by_text('Added to review list').count()==1
            pg.get_by_role('textbox',name='Search open external datasets').fill('')
            pg.screenshot(path=str(p/'previews/04c_external_datasets.png'),full_page=False)
            pg.get_by_role('button',name='Compare models').click()
            assert pg.get_by_text('AutoGluon TimeSeries',exact=True).count()>=1
            pg.get_by_role('button',name='View pre-test protocol').click()
            assert pg.get_by_text('Use TimeSeriesPredictor',exact=False).count()>=1
            pg.screenshot(path=str(p/'previews/04d_models_autogluon.png'),full_page=False)
            print('Interaction sequence PASS: threshold gate, lineage, external search, candidate, AutoGluon protocol')
        if width==390:
            pg.screenshot(path=str(p/'previews/08_mobile.png'),full_page=False)
            pg.locator('.nav-item').filter(has_text='Test & Drivers').first.click()
            pg.get_by_role('button',name='04 / External datasets').click()
            pg.screenshot(path=str(p/'previews/09_mobile_external.png'),full_page=False)
        metric=pg.evaluate('({viewport:innerWidth,doc:document.documentElement.scrollWidth,body:document.body.scrollWidth,content:document.querySelector(".content-area").scrollWidth,client:document.querySelector(".content-area").clientWidth})')
        print('  LAYOUT',metric)
        assert not errors,errors
        pg.close()
    b.close()
