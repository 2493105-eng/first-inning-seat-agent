from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from api.recommend import handler
from engine import ROOT
class Local(SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,directory=str(ROOT/'public'),**kwargs)
    def do_POST(self):
        if self.path!='/api/recommend': return self.send_error(404)
        handler.do_POST(self)
if __name__=='__main__':
    print('http://localhost:8501',flush=True)
    ThreadingHTTPServer(('127.0.0.1',8501),Local).serve_forever()
