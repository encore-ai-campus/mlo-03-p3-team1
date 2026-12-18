import subprocess,csv
raw=subprocess.check_output(['curl','--noproxy','*','-fsS','--max-time','8','http://192.168.0.124:9000/stats;csv'])
rows=csv.DictReader(raw.decode().lstrip('# ').splitlines())
states={r['svname']:r['status'] for r in rows if r['pxname']=='nginx-server' and r['svname']!='BACKEND'}
if states=={'Nginx-01':'UP','Nginx-02':'MAINT'}:
    print('green')
elif states=={'Nginx-01':'MAINT','Nginx-02':'UP'}:
    print('blue')
else:
    raise RuntimeError(str(states))
