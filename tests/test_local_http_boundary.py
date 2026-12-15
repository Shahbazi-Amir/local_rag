from unittest import TestCase
from registry_api import local_http_boundary


class BoundaryTests(TestCase):
    def test_denies_before_any_handler_and_preserves_headers(self):
        calls=[]
        def app(env,start):
            calls.append(env)
            start("200 OK",[("Content-Security-Policy","default-src 'none'")])
            return [b"fixture"]
        guarded=local_http_boundary(app)
        env={"HTTP_HOST":"localhost:8765","SERVER_PORT":"8765","REMOTE_ADDR":"127.0.0.1"}
        def run(**changes):
            seen=[]
            data=b"".join(guarded({**env,**changes},lambda s,h,e=None:seen.append((s,dict(h)))))
            return seen[0],data
        for changes in ({"REMOTE_ADDR":"192.0.2.1"},{"HTTP_HOST":"localhost:8766"},
                        {"HTTP_HOST":"localhost:8765@bad.example"},
                        {"HTTP_ORIGIN":"null"},{"HTTP_ORIGIN":"http://localhost:8766"},
                        {"HTTP_SEC_FETCH_SITE":"same-site"},{"HTTP_HOST":""}):
            self.assertEqual(run(**changes)[0][0],"403 Forbidden")
        self.assertFalse(calls)
        (status,headers),data=run(HTTP_ORIGIN="http://localhost:8765",HTTP_SEC_FETCH_SITE="same-origin")
        self.assertEqual(status,"200 OK")
        self.assertEqual(data,b"fixture")
        self.assertEqual(headers["Content-Security-Policy"],"default-src 'none'")
        self.assertEqual(headers["X-Frame-Options"],"DENY")
