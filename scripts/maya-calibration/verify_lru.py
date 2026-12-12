import collections,importlib.util,io,json,random,resource,sys,unittest
resource.setrlimit(resource.RLIMIT_CPU,(3,3))
resource.setrlimit(resource.RLIMIT_AS,(256*2**20,256*2**20))
resource.setrlimit(resource.RLIMIT_FSIZE,(0,0))
resource.setrlimit(resource.RLIMIT_NOFILE,(64,64))
spec=importlib.util.spec_from_file_location('generated_lru',sys.argv[1]);mod=importlib.util.module_from_spec(spec);sys.modules[spec.name]=mod;spec.loader.exec_module(mod)
LRU=mod.LRUCache
class Contract(unittest.TestCase):
 def test_basic_put_get(self):
  c=LRU(2);self.assertIsNone(c.get('missing'));c.put('a',1);c.put('b',2);self.assertEqual(c.get('a'),1);self.assertEqual(c.get('b'),2)
 def test_get_updates_recency(self):
  c=LRU(2);missing=c.get('missing');c.put('a',1);c.put('b',2);self.assertEqual(c.get('a'),1);c.put('c',3);self.assertEqual(c.get('b'),missing);self.assertEqual(c.get('a'),1);self.assertEqual(c.get('c'),3)
 def test_update_existing_key(self):
  c=LRU(2);missing=c.get('missing');c.put('a',1);c.put('b',2);c.put('a',10);c.put('c',3);self.assertEqual(c.get('a'),10);self.assertEqual(c.get('b'),missing);self.assertEqual(c.get('c'),3)
 def test_capacity_one(self):
  c=LRU(1);missing=c.get('missing');c.put('a',1);c.put('a',2);self.assertEqual(c.get('a'),2);c.put('b',3);self.assertEqual(c.get('a'),missing);self.assertEqual(c.get('b'),3)
 def test_zero_and_none_values(self):
  c=LRU(2);c.put('zero',0);c.put('none',None);self.assertEqual(c.get('zero'),0);self.assertIsNone(c.get('none'));c.put('third',3);self.assertIsNone(c.get('none'));self.assertEqual(c.get('third'),3)
 def test_random_operations_against_reference(self):
  for capacity in [1,2,7]:
   with self.subTest(capacity=capacity):
    c=LRU(capacity);missing=c.get('missing');oracle=collections.OrderedDict();rng=random.Random(7412)
    for i in range(1000):
     key='k'+str(rng.randrange(12))
     if rng.randrange(3):
      value=rng.randrange(-3,50);c.put(key,value)
      if key in oracle:del oracle[key]
      oracle[key]=value
      if len(oracle)>capacity:oracle.popitem(last=False)
     else:
      expected=missing
      if key in oracle:expected=oracle.pop(key);oracle[key]=expected
      self.assertEqual(c.get(key),expected,(capacity,i,key))
out=io.StringIO();result=unittest.TextTestRunner(stream=out,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Contract))
print(json.dumps({'file':sys.argv[1],'tests_run':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'passed':result.wasSuccessful(),'details':out.getvalue()}))
raise SystemExit(0 if result.wasSuccessful() else 1)
