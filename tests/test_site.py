import json, unittest, xml.etree.ElementTree as ET
import copy, runpy, re
from pathlib import Path
from html import escape
from html.parser import HTMLParser
from urllib.parse import urlparse, unquote
ROOT=Path(__file__).resolve().parents[1]
class Parser(HTMLParser):
    def __init__(self):super().__init__();self.links=[];self.lang=None;self.headings=0
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=='html':self.lang=attrs.get('lang')
        if tag=='h1':self.headings+=1
        if tag in ('a','link','script'):self.links.append(attrs.get('href',attrs.get('src','')))
BUILD=runpy.run_path(str(ROOT/'scripts/build.py'))
class SiteTests(unittest.TestCase):
    def test_latest_paper_counts_and_metadata(self):
        post=json.loads((ROOT/'content/posts/2026-10-07-mznews-is-live.json').read_text())
        post['category']='Latest'
        post['body']={'en':['No new qualifying papers were found in the sources checked today.'], 'zh':['今天检查的来源中未发现符合条件的新论文。']}
        paper={'title':'Original paper title', 'authors':['First Author','Second Author'], 'journal':'Journal', 'year':'2026', 'url':'https://example.org/paper', 'commentary':{'en':'Editorial discussion.', 'zh':'编辑评论。'}, 'first_online':'2026-10-07', 'publication_status':{'en':'Preprint','zh':'预印本'}, 'read_scope':{'en':'Abstract only','zh':'仅摘要'}, 'doi':'10.1234/example'}
        for count in (0,1,5):
            with self.subTest(count=count):
                post['papers']=[copy.deepcopy(paper) for _ in range(count)]
                BUILD['validate'](post)
        for lang,scope in [('en','Abstract only'),('zh','仅摘要')]:
            rendered=BUILD['paper_metadata'](paper,lang)
            self.assertIn('2026-10-07',rendered)
            self.assertIn(scope,BUILD['paper_read_scope'](paper,lang))
            self.assertIn('10.1234/example',rendered)
        post['papers']=[];post['body']['en']=[]
        with self.assertRaises(AssertionError): BUILD['validate'](post)
        for field,value in [('first_online','2026-02-30'),('read_scope',{'en':'Abstract only'}),('doi','invalid'),('unexpected','private')]:
            invalid=copy.deepcopy(paper);invalid[field]=value
            post['body']['en']=['Coverage statement.'];post['papers']=[invalid]
            with self.subTest(field=field),self.assertRaises((AssertionError,ValueError)): BUILD['validate'](post)

    def test_rating_filter_word_boundaries(self):
        post=json.loads((ROOT/'content/posts/2026-10-07-mznews-is-live.json').read_text())
        post['body']['en']=['Examples demonstrating processing scale.']
        BUILD['validate'](post)
        for text in ('A private rating.', 'Private ratings: 5'):
            post['body']['en']=[text]
            with self.assertRaises(AssertionError): BUILD['validate'](post)

    def test_browser_titles(self):
        for file in ROOT.rglob('*.html'):
            with self.subTest(page=str(file.relative_to(ROOT))):
                self.assertEqual(re.findall(r'<title>(.*?)</title>',file.read_text(),re.S),['mznews'])

    def test_pages_and_links(self):
        for file in ROOT.rglob('*.html'):
            parser=Parser();parser.feed(file.read_text());self.assertIn(parser.lang,['en','zh-CN']);self.assertEqual(parser.headings,1)
            for link in parser.links:
                if not link or link.startswith(('#','https://')):continue
                path=(file.parent/unquote(urlparse(link).path)).resolve()
                self.assertTrue(path.exists(),f'{file}: {link}')
    def test_launch_and_categories(self):
        posts=[json.loads(p.read_text()) for p in (ROOT/'content/posts').glob('*.json')]
        post=next(p for p in posts if p['slug']=='mznews-is-live');self.assertEqual(post['category'],'News');self.assertEqual(post['title']['en'],'mznews is live');self.assertEqual(post['date'],'2026-10-07')
        for cat in ('latest','spotlight','classics'):
            if not any(p['category'].lower()==cat for p in posts):
                self.assertIn('No posts yet.',(ROOT/cat/'index.html').read_text())
        for language in ('','zh/'):
            text=(ROOT/f'posts/2026-10-07-mznews-is-live/{language}index.html').read_text()
            self.assertIn('https://mzwiki.unimz.org',text);self.assertIn('hreflang="en"',text);self.assertIn('hreflang="zh"',text)
    def test_feed(self):
        items=ET.parse(ROOT/'feed.xml').findall('./channel/item');self.assertEqual(len(items),len(list((ROOT/'content/posts').glob('*.json'))));self.assertIn('mznews is live',[i.findtext('title') for i in items])
    def test_custom_domain(self):
        base='https://mznews.unimz.org'
        self.assertEqual(json.loads((ROOT/'site.json').read_text())['url'],base)
        self.assertEqual((ROOT/'CNAME').read_text().strip(),'mznews.unimz.org')
        for file in [*ROOT.rglob('*.html'),ROOT/'feed.xml',ROOT/'sitemap.xml',ROOT/'robots.txt']:
            text=file.read_text()
            self.assertNotIn('unimz.github.io',text)
            self.assertNotIn('/mznews/',text)
        locations=ET.parse(ROOT/'sitemap.xml').findall('.//{http://www.sitemaps.org/schemas/sitemap/0.9}loc')
        self.assertEqual(len(locations),6+2*len(list((ROOT/'content/posts').glob('*.json'))))
        for location in locations:
            self.assertTrue(location.text.startswith(base+'/'))
            target=ROOT/location.text.removeprefix(base+'/')/'index.html'
            self.assertTrue(target.exists(),str(target))
        for file in ROOT.rglob('index.html'):
            path=file.parent.relative_to(ROOT).as_posix()
            expected=base+'/' if path=='.' else base+'/'+path+'/'
            self.assertIn('<link rel="canonical" href="'+expected+'">',file.read_text())
    def test_original_paper_title_score_exception(self):
        post=json.loads((ROOT/'content/posts/2026-10-07-mznews-is-live.json').read_text())
        title=('Pretrained Decision Models in Bioinformatics: Comparable to Active-Learning Screening, '
               'Baseline-Dependent in Cell-Type Annotation, Behind a Trained Mass-Spectrometry Re-scorer')
        paper={'title':title, 'authors':['First Author'], 'journal':'Journal', 'year':'2026',
               'url':'https://example.org/paper', 'commentary':{'en':'Editorial discussion.', 'zh':'编辑评论。'}}
        post['papers']=[paper]
        BUILD['validate'](post)
        for label in ('Score: 5', 'Rating: 5'):
            with self.subTest(label=label), self.assertRaises(AssertionError):
                BUILD['validate']({**post, 'papers':[{**paper, 'title':title+' '+label}]})
        with self.assertRaisesRegex(AssertionError, 'score'):
            BUILD['validate']({**post, 'body':{'en':['An editorial re-scorer.'], 'zh':['编辑评论。']}})
        with self.assertRaisesRegex(AssertionError, 'score'):
            BUILD['validate']({**post, 'papers':[{**paper, 'title':title+'s'}]})

    def test_exact_ms_agg_title_exception(self):
        post=json.loads((ROOT/'content/posts/2026-10-07-mznews-is-live.json').read_text())
        title=('MS-AGG: Learning to Aggregate Tandem Mass Spectrometry Annotation Scores '
               'and Features for Improved Molecular Retrieval')
        paper={'title':title, 'authors':['First Author'], 'journal':'Journal', 'year':'2026',
               'url':'https://example.org/paper', 'commentary':{'en':'Discussion.', 'zh':'解读。'}}
        post['papers']=[paper]
        BUILD['validate'](post)
        with self.assertRaisesRegex(AssertionError, 'score'):
            BUILD['validate']({**post, 'papers':[{**paper, 'title':title+' Score: 5'}]})
        with self.assertRaisesRegex(AssertionError, 'score'):
            BUILD['validate']({**post, 'papers':[{**paper, 'commentary':{'en':'Annotation Scores', 'zh':'注释'}}]})

    def test_public_content(self):
        for file in [*ROOT.rglob('*.html'),*ROOT.glob('content/posts/*.json'),ROOT/'feed.xml']:
            text=file.read_text().lower()
            self.assertNotRegex(text,r'\bratings?\b')
            for word in ('notion','recipient','mailto:','★','☆'):
                self.assertNotIn(word,text,str(file))
            if file.suffix=='.json':
                BUILD['validate'](json.loads(file.read_text()))
                continue
            # Allow the title term only at the headings and searchable title
            # copies that the builder generated from validated source papers.
            page=file.relative_to(ROOT).as_posix()
            for post in BUILD['POSTS']:
                allowed=[paper for paper in post['papers'] if 'score' in paper['title'].lower()]
                if not allowed:
                    continue
                if page in (BUILD['postpath'](post,lang)+'index.html' for lang in ('en','zh')):
                    for paper in allowed:
                        heading='<section class="paper"><h2>'+escape(paper['title'].lower())+'</h2>'
                        masked=heading.replace(escape(paper['title'].lower()),
                                               escape(BUILD['title_for_score_check'](paper['title'])),1)
                        self.assertIn(heading,text)
                        text=text.replace(heading,masked,1)
                elif page=='search/index.html':
                    masked={**post, 'papers':[{**paper, 'title':BUILD['title_for_score_check'](paper['title'])}
                                               for paper in post['papers']]}
                    original_card=BUILD['card'](post,'search/',True).lower()
                    self.assertIn(original_card,text)
                    text=text.replace(original_card,BUILD['card'](masked,'search/',True).lower(),1)
            self.assertNotIn('score',text,str(file))
if __name__=='__main__':unittest.main()
