"""Parser contract with invented publisher-like HTML, no network."""
from unittest import TestCase
from q08_publisher_intake import archive_candidates,article_metadata,BASE,batches

class Q08PublisherIntakeTests(TestCase):
    def test_exact_publisher_identity_and_rights(self):
        raw=("""
        <html><meta name="citation_doi" content="10.34172/mj.2024.999">
        <meta name="citation_firstpage" content="171"><meta name="citation_lastpage" content="180">
        <p>45(2): 171-180. doi: 10.34172/mj.2024.999</p>
        <h2>چکیده</h2><a href="/PDF/mj-45-171.pdf">PDF</a>
        <a href="http://creativecommons.org/licenses/by/4.0/">license</a></html>
        """).encode()
        row=article_metadata(raw,"mj-999",45,2)
        self.assertEqual(row["pages"],10)
        self.assertEqual(row["pdf_url"],BASE+"/PDF/mj-45-171.pdf")
        for changed in (
            raw.replace(b"/licenses/by/4.0/",b"/licenses/by-nc/4.0/"),
            raw.replace(b'content="180"',b'content="181"'),
            raw.replace(b'/PDF/mj-45-171.pdf',b'https://example.invalid/PDF/mj-45-171.pdf'),
        ):
            with self.assertRaises(ValueError):
                article_metadata(changed,"mj-999",45,2)
        archive=b'<a href="/fa/Article/mj-12">A</a><a href="/Article/mj-12">dup</a><a href="https://example.invalid/Article/mj-99">bad</a>'
        self.assertEqual(archive_candidates(archive,BASE+"/fa/Archive/45/2"),["mj-12"])

    def test_batch_byte_bound(self):
        rows=[{"bytes":16*1024**2} for _ in range(5)]
        self.assertEqual([len(x) for x in batches(rows)],[2,2,1])
