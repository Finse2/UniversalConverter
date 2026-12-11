API_VERSION=1
NAME='Uppercase UTF-8 text'
def convert(source,output,stop):
    if stop.is_set(): return
    output.write_text(source.read_text(encoding='utf-8').upper(),encoding='utf-8')
