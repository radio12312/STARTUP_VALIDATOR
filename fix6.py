import pathlib  
t = pathlib.Path('tests/test_mvp_validation.py').read_text()  
t = t.replace('config.get(\" "state\, {})', 'config.state')  
pathlib.Path('tests/test_mvp_validation.py').write_text(t)  
print('Fixed') 
