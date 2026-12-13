"""Data catalog and revision/state fences for existing GG component renderers."""
from copy import deepcopy
import json
import unittest

from backend import declarative_panel as p


def example():
    return dict(schema=p.SCHEMA,catalog_id=p.CATALOG,id="lesson",title="Own declared panel",source=dict(id="owned-data",version="v1",data=dict(points=[dict(id="one",name="First",lat=59,lon=18,n=3),dict(id="two",name="Second",lat=60,lon=19,n=5)])),components=[
        dict(id="form",kind="FORM",label="Parameters",fields=[dict(id="factor",label="Factor",type="NUMBER",min=0,max=10,default=2),dict(id="name",label="Name",type="TEXT",default="Original"),dict(id="enabled",label="Enabled",type="BOOLEAN",default=True)]),
        dict(id="range",kind="SLIDER",label="Value",min=0,max=20,step=1,default=3),
        dict(id="total",kind="RESULT",label="Product",expression=dict(fn="MUL",args=[dict(field="form.factor"),dict(field="range.value")])),
        dict(id="table",kind="TABLE",label="Rows",data_key="points",columns=[dict(key="name",label="Name"),dict(key="n",label="Number")]),
        dict(id="map",kind="MAP",label="Local coordinate map",data_key="points",latitude="lat",longitude="lon")])


def call(view,op,**args):
    return p.command(dict(op=op,document=view["document"],expected_revision=view["revision"],**args))


class PanelTests(unittest.TestCase):
    def test_retained_invalid_field_only_blocks_actual_nested_dependencies(self):
        document=example();document['components'][0]['fields'].append(dict(id='bias',label='Bias',type='NUMBER',min=0,max=10,default=2))
        document['components'] += [
            dict(id='independent',kind='RESULT',label='Independent',expression=dict(fn='MUL',args=[dict(field='range.value'),dict(literal=2)])),
            dict(id='sameform',kind='RESULT',label='Other valid field in same FORM',expression=dict(fn='MUL',args=[dict(field='form.bias'),dict(literal=4)])),
            dict(id='nested',kind='RESULT',label='Valid nested math',expression=dict(fn='ADD',args=[dict(fn='MUL',args=[dict(field='range.value'),dict(literal=2)]),dict(fn='SUM',args=[dict(field='form.bias'),dict(literal=1)])])),
            dict(id='nestedbad',kind='RESULT',label='Bad field nested in math',expression=dict(fn='SUM',args=[dict(literal=7),dict(fn='MUL',args=[dict(field='range.value'),dict(fn='ADD',args=[dict(field='form.factor'),dict(literal=1)])])]))]
        view=p.command(dict(op='open',document=document));view=call(view,'input',component_id='form',field='factor',value=9)
        saved=call(view,'export');edited=deepcopy(saved['document']);edited['components'][0]['fields'][0]['max']=5
        retained=p.command(dict(op='open',document=edited))
        changed=call(retained,'input',component_id='range',field='value',value=5)
        rows={c['id']:c for c in changed['components']}
        self.assertEqual(changed['document']['state']['form']['factor'],9)
        self.assertEqual((rows['total']['value'],rows['nestedbad']['value']),(27,37))
        self.assertEqual(rows['nestedbad']['reason'],'PANEL_SAVED_STATE_INCOMPATIBLE')
        for key,value in (('independent',10),('sameform',8),('nested',13)):
            self.assertEqual(rows[key]['status'],'CURRENT');self.assertEqual(rows[key]['value'],value)
        bias=call(changed,'input',component_id='form',field='bias',value=3)
        self.assertEqual(next(c for c in bias['components'] if c['id']=='sameform')['value'],12)
        self.assertEqual(bias['document']['last_results']['total'],27)
        literal=call(bias,'update',sequence=1,patch=dict(components=[dict(id='newliteral',kind='RESULT',label='Independent constant',expression=dict(literal=7))]))
        self.assertEqual(next(c for c in literal['components'] if c['id']=='newliteral')['value'],7)
        self.assertEqual(next(c for c in literal['components'] if c['id']=='newliteral')['status'],'CURRENT')
        independent_update=call(literal,'update',sequence=2,patch=dict(components=[dict(id='independent',kind='RESULT',label='Updated independent math',expression=dict(fn='MUL',args=[dict(field='range.value'),dict(literal=3)])),dict(id='newliteral',kind='RESULT',label='Updated independent constant',expression=dict(literal=8))]))
        independent_rows={c['id']:c for c in independent_update['components']}
        self.assertEqual(independent_rows['independent']['value'],15)
        self.assertEqual(independent_rows['newliteral']['value'],8)
        self.assertEqual(independent_rows['independent']['status'],'CURRENT')
        self.assertEqual(independent_rows['total']['value'],27)
        preserved=call(independent_update,'export')
        self.assertEqual(preserved['document']['saved_binding'],saved['document']['saved_binding'])
        self.assertEqual(preserved['document']['last_results']['total'],27)
        repaired=call(preserved,'input',component_id='form',field='factor',value=4)
        self.assertEqual(repaired['document']['last_results']['total'],20)
        self.assertEqual(repaired['document']['last_results']['nestedbad'],32)
        self.assertEqual(repaired['document']['state']['form'],dict(factor=4,name='Original',enabled=True,bias=3))

    def test_retained_invalid_slider_is_field_local_and_does_not_unlock_orphan_bindings(self):
        document=example();document['components'].append(dict(id='formonly',kind='RESULT',label='Valid form calculation',expression=dict(fn='MUL',args=[dict(field='form.factor'),dict(literal=2)])))
        view=p.command(dict(op='open',document=document));view=call(view,'input',component_id='range',field='value',value=5)
        saved=call(view,'export');edited=deepcopy(saved['document']);edited['components'][1]['max']=4
        retained=p.command(dict(op='open',document=edited));changed=call(retained,'input',component_id='form',field='factor',value=4)
        self.assertEqual(changed['document']['state']['range']['value'],5)
        self.assertEqual(next(c for c in changed['components'] if c['id']=='total')['value'],10)
        self.assertEqual(next(c for c in changed['components'] if c['id']=='total')['reason'],'PANEL_SAVED_STATE_INCOMPATIBLE')
        valid=next(c for c in changed['components'] if c['id']=='formonly')
        self.assertEqual(valid['status'],'CURRENT');self.assertEqual(valid['value'],8)
        raw=deepcopy(changed['document']);raw['state']['form']['orphan']=99
        orphan=p.command(dict(op='open',document=raw))
        result=call(orphan,'update',sequence=1,patch=dict(components=[dict(id='forbidden',kind='RESULT',label='No hidden input',expression=dict(field='form.orphan')),dict(id='newliteral',kind='RESULT',label='Still independent',expression=dict(literal=7))]))
        self.assertEqual(next(c for c in result['components'] if c['id']=='forbidden')['reason'],'PANEL_FIELD_UNAVAILABLE')
        self.assertEqual(next(c for c in result['components'] if c['id']=='newliteral')['value'],7)
        repaired=call(result,'input',component_id='range',field='value',value=3)
        self.assertEqual(repaired['document']['last_results']['total'],12)
        self.assertEqual(repaired['document']['state']['form']['orphan'],99)

    def test_saved_incompatible_range_type_and_export_preserve_all_original_state_and_results(self):
        view=p.command(dict(op='open',document=example()))
        view=call(view,'input',component_id='form',field='factor',value=9)
        view=call(view,'input',component_id='form',field='name',value='Keep typed name')
        saved=call(view,'export');original=deepcopy(saved['document'])
        for change in ('range','type'):
            with self.subTest(change=change):
                document=deepcopy(original)
                if change=='range':document['components'][0]['fields'][0]['max']=5
                else:document['components'][0]['fields'][0]=dict(id='factor',label='Factor',type='TEXT',default='New default')
                reopened=p.command(dict(op='open',document=document))
                self.assertTrue(reopened['stale']);self.assertTrue(reopened['read_only'])
                self.assertEqual(reopened['document']['state'],original['state'])
                self.assertEqual(reopened['document']['last_results'],original['last_results'])
                self.assertEqual(next(c for c in reopened['components'] if c['id']=='total')['value'],27)
                exported=call(reopened,'export')
                self.assertEqual(exported['document']['saved_binding'],original['saved_binding'])
                self.assertEqual(exported['document']['state'],original['state'])
                self.assertEqual(exported['document']['last_results'],original['last_results'])
                again=p.command(dict(op='open',document=json.loads(exported['json'])))
                self.assertTrue(again['stale']);self.assertTrue(again['read_only'])
                self.assertEqual(again['document'],exported['document'])

    def test_kind_change_is_local_and_explicit_field_correction_keeps_other_choices(self):
        view=p.command(dict(op='open',document=example()))
        view=call(view,'input',component_id='form',field='factor',value=9)
        view=call(view,'input',component_id='table',field='selected_id',value='two')
        saved=call(view,'export');original=deepcopy(saved['document'])
        changed=call(saved,'update',sequence=1,patch=dict(components=[dict(id='form',kind='SLIDER',label='Cannot change identity',min=0,max=20,step=1,default=1)]))
        self.assertEqual(changed['document']['components'][0],original['components'][0])
        self.assertEqual(changed['document']['state'],original['state'])
        self.assertEqual(changed['document']['last_results'],original['last_results'])
        self.assertEqual(changed['components'][0]['reason'],'PANEL_COMPONENT_KIND_CHANGED')
        new=call(changed,'update',sequence=2,patch=dict(components=[dict(id='newslider',kind='SLIDER',label='New identity',min=0,max=20,step=1,default=1)]))
        self.assertEqual(new['document']['state']['form'],original['state']['form'])
        self.assertEqual(new['document']['state']['newslider'],dict(value=1))
        document=deepcopy(original);document['components'][0]['fields'][0]['max']=5
        stale=p.command(dict(op='open',document=document))
        name=call(stale,'input',component_id='form',field='name',value='Explicit correction')
        self.assertEqual(name['document']['state']['form']['factor'],9)
        self.assertEqual(name['document']['last_results'],original['last_results'])
        corrected=call(name,'input',component_id='form',field='factor',value=4)
        expected=deepcopy(original['state']);expected['form'].update(factor=4,name='Explicit correction')
        self.assertEqual(corrected['document']['state'],expected)
        self.assertFalse(corrected['read_only'])
        self.assertEqual(corrected['document']['last_results']['total'],12)
        rebound=call(corrected,'export');self.assertFalse(rebound['stale'])
        self.assertEqual(p.command(dict(op='open',document=json.loads(rebound['json'])))['document'],rebound['document'])

    def test_retained_orphan_fields_and_results_export_but_never_bind_current_expressions(self):
        view=p.command(dict(op='open',document=example()))
        view=call(view,'input',component_id='form',field='factor',value=9)
        original=deepcopy(view['document']['state'])
        form=deepcopy(view['document']['components'][0]);form['fields']=[f for f in form['fields'] if f['id']!='factor']
        form['fields'].append(dict(id='newfactor',label='New identity',type='NUMBER',min=0,max=10,default=4))
        changed=call(view,'update',sequence=1,patch=dict(components=[form,dict(id='orphan',kind='RESULT',label='Forbidden old binding',expression=dict(field='form.factor'))]))
        self.assertEqual(changed['document']['state']['form']['factor'],9)
        self.assertEqual(changed['document']['state']['form']['newfactor'],4)
        row=next(c for c in changed['components'] if c['id']=='orphan')
        self.assertEqual(row['reason'],'PANEL_FIELD_UNAVAILABLE');self.assertIsNone(row['value'])
        exported=call(changed,'export')
        self.assertEqual(exported['document']['state']['form']['factor'],original['form']['factor'])
        self.assertEqual(exported['document']['last_results']['total'],27)
        self.assertNotIn('orphan',exported['document']['last_results'])
        removed=deepcopy(exported['document']);removed['components']=[c for c in removed['components'] if c['id']!='total']
        removed_view=p.command(dict(op='open',document=removed));removed_export=call(removed_view,'export')
        self.assertEqual(removed_export['document']['last_results']['total'],27)
        self.assertEqual(removed_export['document']['state'],exported['document']['state'])
        valid=call(exported,'update',sequence=2,patch=dict(components=[dict(id='orphan',kind='RESULT',label='Declared new binding',expression=dict(field='form.newfactor'))]))
        self.assertEqual(next(c for c in valid['components'] if c['id']=='orphan')['value'],4)

    def test_published_id_regex_uses_search_semantics_and_rejects_all_extra_characters(self):
        import re
        pattern=p.catalog()['document_schema']['$defs']['id']['pattern']
        for identity in ('a','lesson','A0_-','a'*64):
            self.assertIsNotNone(re.search(pattern,identity))
            document=example();document['id']=identity
            self.assertEqual(p.command(dict(op='open',document=document))['document']['id'],identity)
        for identity in ('','!lesson','lesson\n','lesson\r\n','lesson\r','lesson\u2028','ålesson','lesson!','1lesson','a'*65):
            with self.subTest(identity=repr(identity)):
                self.assertIsNone(re.search(pattern,identity))
                document=example();document['id']=identity
                result=json.loads(p.json_command(json.dumps(dict(op='open',document=document))))
                self.assertEqual(result['reason'],'PANEL_ID_INVALID')

    def test_published_support_schema_parameters_and_function_versions_match_actual_catalog(self):
        value=p.catalog();schema=value['document_schema'];defs=schema['$defs']
        self.assertEqual(value['operations'],list(p.OPERATIONS))
        self.assertEqual(schema['properties']['catalog_id']['const'],p.CATALOG)
        self.assertEqual(schema['properties']['schema']['const'],p.SCHEMA)
        supported={c['properties']['kind']['const']:c for c in defs['component']['oneOf'] if 'const' in c['properties']['kind']}
        self.assertEqual(set(supported),p.KINDS)
        for component in value['components']:
            self.assertTrue(component['renderer'])
            for parameter in component['parameters']:
                self.assertIn(parameter['name'],supported[component['kind']]['properties'])
                self.assertIn(parameter['name'],supported[component['kind']]['required'])
                self.assertTrue(parameter['description'])
        for function in value['functions']:
            self.assertEqual(function['version'],p.ENGINE)
            self.assertEqual(function['arity'],p.FUNCTIONS[function['name']])
            self.assertTrue(function['parameters'][0]['description'])
        def references(node):
            if isinstance(node,dict):
                if '$ref' in node:self.assertIn(node['$ref'].removeprefix('#/$defs/'),defs)
                for child in node.values():references(child)
            elif isinstance(node,list):
                for child in node:references(child)
        references(schema)
        self.assertEqual(json.loads(p.json_command('{"op":"catalog"}')),value)
        self.assertEqual(value['action_authority'],'NONE')

    def test_bad_component_update_is_local_and_never_resets_existing_typed_values(self):
        view=p.command(dict(op='open',document=example()))
        view=call(view,'input',component_id='form',field='name',value='Keep exact choice')
        invalid=deepcopy(example()['components'][0]);invalid['fields'][0]['max']=1
        updated=call(view,'update',sequence=1,patch=dict(components=[invalid,dict(id='new',kind='RESULT',label='Independent',expression=dict(literal=4))]))
        self.assertEqual(updated['document']['state'],view['document']['state'])
        self.assertEqual(next(c for c in updated['components'] if c['id']=='form')['reason'],'PANEL_VALUE_OUT_OF_RANGE')
        self.assertEqual(next(c for c in updated['components'] if c['id']=='new')['value'],4)
        replaced=call(updated,'update',sequence=2,patch=dict(components=[dict(id='form',kind='QML<script>',label='Inert',url='https://invalid')]))
        self.assertEqual(replaced['document']['state'],updated['document']['state'])
        self.assertEqual(replaced['document']['components'][0]['kind'],'FORM')
        self.assertEqual(replaced['components'][0]['status'],'ERROR_RETAINED')
        self.assertEqual(replaced['action_authority'],'NONE');self.assertEqual(replaced['model_calls'],0)
        self.assertEqual(replaced['document']['events'][-1]['kind'],'UPDATE')

    def test_source_rows_detail_and_missing_selection_remain_revision_bound_without_losing_id(self):
        view=p.command(dict(op='open',document=example()))
        for component in ('table','map'):view=call(view,'input',component_id=component,field='selected_id',value='two')
        source=deepcopy(view['document']['source']);source['data']['points'].reverse()
        changed=call(view,'update',sequence=1,patch=dict(source=source))
        for component in ('table','map'):
            row=next(c for c in changed['components'] if c['id']==component)
            self.assertEqual(row['selected_row'],next(r for r in row['rows'] if r['id']=='two'))
        self.assertTrue(changed['stale'])
        source['data']['points']=[r for r in source['data']['points'] if r['id']!='two']
        missing=call(changed,'update',sequence=2,patch=dict(source=source))
        for component in ('table','map'):
            row=next(c for c in missing['components'] if c['id']==component)
            self.assertEqual(row['state']['selected_id'],'two')
            self.assertIsNone(row['selected_row']);self.assertEqual(row['selection_status'],'MISSING')
        self.assertEqual(missing['document']['state']['form'],view['document']['state']['form'])

    def test_adversarial_fragments_unknown_operations_and_invalid_data_cannot_mutate_original(self):
        view=p.command(dict(op='open',document=example()));original=deepcopy(view['document'])
        bad=[dict(op='EXEC',document=original),dict(op='open',document=dict(original,catalog_id='remote-catalog'))]
        for patch in (dict(components=[example()['components'][0],example()['components'][0]]),dict(source={'url':'https://invalid'}),dict(title=['incomplete'])):
            bad.append(dict(op='update',document=original,expected_revision=view['revision'],sequence=1,patch=patch))
        for request in bad:
            with self.subTest(op=request['op']):
                result=json.loads(p.json_command(json.dumps(request)))
                self.assertEqual(result['status'],'ERROR_RETAINED')
                self.assertNotIn('document',result)
                self.assertEqual(result['action_authority'],'NONE')
                self.assertEqual(view['document'],original)
        for value in (True,'2',None,1e13):
            result=call(view,'input',component_id='form',field='factor',value=value)
            self.assertEqual(result['document'],original)
        self.assertEqual(p.command(dict(op='open',document=original))['document'],original)

    def test_same_catalog_function_schema_and_pure_parameter_interaction(self):
        cat=p.command(dict(op="catalog"));view=p.command(dict(op="open",document=example()))
        self.assertEqual(cat["catalog_id"],view["catalog_id"])
        self.assertEqual({r["kind"] for r in cat["components"]},p.KINDS)
        self.assertEqual(view["status"],"READY")
        self.assertEqual(next(c for c in view["components"] if c["id"]=="total")["value"],6)
        updated=call(view,"input",component_id="range",field="value",value=5)
        self.assertEqual(next(c for c in updated["components"] if c["id"]=="total")["value"],10)
        self.assertEqual(updated["document"]["state"]["form"]["name"],"Original")
        self.assertEqual(updated["model_calls"],0);self.assertEqual(updated["action_authority"],"NONE")

    def test_extraction_is_separate_and_corrected_field_keeps_other_inputs(self):
        view=p.command(dict(op="open",document=example()))
        proposal=call(view,"extract",component_id="form",field="factor",raw_value="9",origin="declared conversation field")
        self.assertEqual(proposal["document"]["state"],view["document"]["state"])
        failed=call(proposal,"apply_candidate",component_id="form",field="factor")
        self.assertEqual(failed["status"],"ERROR_RETAINED")
        self.assertEqual(failed["document"]["state"],view["document"]["state"])
        correction=call(proposal,"extract",component_id="form",field="factor",raw_value=9,origin="declared correction")
        applied=call(correction,"apply_candidate",component_id="form",field="factor")
        self.assertEqual(applied["document"]["state"]["form"],dict(factor=9,name="Original",enabled=True))
        self.assertFalse(applied["document"]["candidates"])
        self.assertEqual(len(applied["document"]["events"]),3)

    def test_stream_complete_fragments_preserve_stable_fields_and_local_last_good_result(self):
        view=p.command(dict(op="open",document=example()))
        view=call(view,"input",component_id="form",field="name",value="Keep my choice")
        view=call(view,"input",component_id="table",field="selected_id",value="two")
        patch=dict(components=[dict(id="extra",kind="RESULT",label="Added",expression=dict(literal=7)),dict(id="total",kind="RESULT",label="Broken local expression",expression=dict(fn="DIV",args=[dict(literal=1),dict(literal=0)]))])
        updated=call(view,"update",sequence=1,patch=patch)
        self.assertEqual(updated["status"],"PARTIAL")
        self.assertEqual(updated["document"]["state"],view["document"]["state"])
        output=next(c for c in updated["components"] if c["id"]=="total")
        self.assertEqual(output["value"],6);self.assertEqual(output["reason"],"PANEL_DIVISION_BY_ZERO")
        self.assertEqual(next(c for c in updated["components"] if c["id"]=="extra")["value"],7)
        self.assertTrue(updated["stale"])
        duplicate=call(updated,"update",sequence=1,patch=patch)
        self.assertEqual(duplicate["revision"],updated["revision"])
        wrong=call(updated,"update",sequence=1,patch=dict(title="Different"))
        self.assertEqual(wrong["reason"],"PANEL_SEQUENCE_CONFLICT")
        self.assertEqual(wrong["document"],updated["document"])

    def test_save_reopen_same_data_and_detect_changed_source_schema_engine(self):
        view=p.command(dict(op="open",document=example()))
        view=call(view,"input",component_id="range",field="value",value=8)
        saved=call(view,"export")
        restored=p.command(dict(op="open",document=json.loads(saved["json"])))
        self.assertEqual(saved["document"],restored["document"]);self.assertFalse(restored["stale"])
        self.assertEqual(restored['document']['source']['data_revision'],restored['source']['data_revision'])
        for field in ("data","schema"):
            doc=deepcopy(restored["document"])
            if field=="data":doc["source"]["data"]["points"][0]["n"]=99
            else:doc["components"][0]["fields"][0]["max"]=11
            changed=p.command(dict(op="open",document=doc));self.assertTrue(changed["stale"])
            if field=='data':
                self.assertFalse(changed['source']['revision_matches'])
                self.assertEqual(changed['source']['captured_data_revision'],restored['source']['data_revision'])
                rebound=call(changed,'export')
                self.assertTrue(rebound['source']['revision_matches']);self.assertFalse(rebound['stale'])
        engine=p.ENGINE
        try:
            p.ENGINE="other"
            self.assertTrue(p.command(dict(op="open",document=restored["document"]))["stale"])
        finally:p.ENGINE=engine

    def test_unsupported_invalid_component_and_executable_text_have_no_effect(self):
        doc=example();doc["components"].append(dict(id="inert",kind="ArbitraryQml",label="<img src='https://invalid'>",source="import os;exit()"))
        doc["components"].append(dict(id="broken",kind="FORM",label="Broken",fields="incomplete"))
        view=p.command(dict(op="open",document=doc))
        self.assertEqual(view["status"],"PARTIAL")
        self.assertEqual(view["components"][-2]["requested_kind"],"ArbitraryQml")
        self.assertEqual(view["components"][-1]["kind"],"UNSUPPORTED")
        self.assertEqual(view["components"][2]["value"],6)
        self.assertEqual(view["action_authority"],"NONE")
        for expr in (dict(script="1+1"),dict(fn="EXEC",args=[]),dict(field="missing.value")):
            changed=call(view,"update",sequence=1,patch=dict(components=[dict(id="total",kind="RESULT",label="Inert",expression=expr)]))
            self.assertEqual(changed["components"][2]["status"],"ERROR_RETAINED")
            self.assertEqual(changed["components"][2]["value"],6)

    def test_raw_json_bounds_duplicate_nan_revision_and_catalog_rejected(self):
        self.assertEqual(json.loads(p.json_command('{"op":"catalog","op":"open"}'))["reason"],"PANEL_DUPLICATE_KEY")
        self.assertEqual(json.loads(p.json_command('{"op":"open","x":NaN}'))["reason"],"PANEL_NUMBER_INVALID")
        self.assertEqual(json.loads(p.json_command('{'))["status"],"ERROR_RETAINED")
        self.assertEqual(json.loads(p.json_command("x"*(p.MAX_BYTES+1)))["reason"],"PANEL_BYTE_LIMIT")
        doc=example();doc["catalog_id"]="other.version"
        self.assertEqual(json.loads(p.json_command(json.dumps(dict(op="open",document=doc))))["reason"],"PANEL_CATALOG_UNSUPPORTED")
        view=p.command(dict(op="open",document=example()))
        bad=p.command(dict(op="input",document=view["document"],expected_revision="old",component_id="range",field="value",value=5))
        self.assertEqual(bad["status"],"STALE");self.assertEqual(bad["document"],view["document"])


if __name__ == "__main__":unittest.main()
