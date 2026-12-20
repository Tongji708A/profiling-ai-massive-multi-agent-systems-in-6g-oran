# SPDX-License-Identifier: Apache-2.0
"""Replace the two Python functions with an inference engine and registered tools."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from afs_edge import submit,envelope
from afs_edge.runtime import Runner
import json
def batch_extract(calls):
    return [str(json.loads(c.prefix)[-1][1]) for c in calls]
def tool(c):
    return str(int(dict(c.parents)['read'])-int(c.delta))
dag={'read':[],'adjust':['read']}
steps=[('read','allocation'),('adjust','5')]
if __name__=='__main__':
    edge=Runner(batch_extract,tool,allowed=dag)
    tasks=[envelope('case'+str(i),json.dumps([[0,110+i,3]]),dag,steps,cohort='burst',extent=2) for i in range(2)]
    assert edge.wait_seconds(1,.010,2)>0 and edge.wait_seconds(2,.020,2)==0
    result=[json.loads(x) for x in edge.batch(tasks)]
    assert [r['outputs']['adjust'] for r in result]==['105','106']
    assert not any(edge.edge.usage().values())
    print(json.dumps(result,indent=2))
