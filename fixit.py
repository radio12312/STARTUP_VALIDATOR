import sys  
with open('tests/test_mvp_validation.py', 'r') as f:  
    content = f.read()  
content = content.replace('config.get(\" "state\, {})', 'config.state')  
with open('tests/test_mvp_validation.py', 'w') as f:  
    f.write(content)  
print('Fixed') 
