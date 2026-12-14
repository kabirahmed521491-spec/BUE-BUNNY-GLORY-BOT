p = 'app.py'
s = open(p, encoding='utf-8').read()
target = 'ACCESS_KEYS = {'
i = s.find(target)
j = s.find('\n}', i)
d = eval(s[i+len(target)-1:j+2])
d['MY_CUSTOM_KEY'] = 'Walid_VIP'
s = s[:i] + 'ACCESS_KEYS = ' + repr(d) + s[j+2:]
open(p, 'w', encoding='utf-8').write(s)
print('ADDED_OK')
