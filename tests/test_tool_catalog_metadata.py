"""Installed native declaration metadata and actual command-row projection."""
import ast
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
ROOT=Path(__file__).resolve().parents[1]


class ToolCatalogMetadataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtGui import QGuiApplication
        cls.app=QGuiApplication.instance() or QGuiApplication([])
        if cls.app.platformName()!='offscreen':raise RuntimeError('OWNED_OFFSCREEN_ONLY')

    def test_existing_native_tool_descriptions_and_schema_are_preserved_exactly(self):
        from backend.workbench_registry import _tool_catalog
        tree=ast.parse((ROOT/'tools/blender/gg_blender_mcp.py').read_text(encoding='utf-8'))
        table=next(n.value for n in tree.body if isinstance(n,ast.Assign)
                   and any(isinstance(t,ast.Name) and t.id=='TOOLS' for t in n.targets))
        native={t['name']:t for t in ast.literal_eval(table)}
        with patch('socket.socket',side_effect=AssertionError('NETWORK_FORBIDDEN')):
            rows=_tool_catalog(ROOT,'blender')['operations']
        self.assertTrue(set(native)<={r['operation'] for r in rows})
        for row in rows:
            with self.subTest(operation=row['operation']):
                if row['operation'] not in native:
                    # The existing CLI also declares its MCP service command;
                    # it must not inherit another tool's schema/description.
                    self.assertNotIn('tool_definition',row)
                    continue
                declared=row['tool_definition'];expected=native[row['operation']]
                self.assertEqual(declared['description'],expected['description'])
                self.assertEqual(declared['inputSchema'],expected['inputSchema'])
                self.assertEqual(declared['provenance'],'SOURCE_DECLARATION')
                self.assertEqual(declared['integration'],'NOT_VERIFIED')
                self.assertEqual(declared['action_authority'],'NONE')
                self.assertEqual(row['action_authority'],'NONE')
                self.assertTrue(row['reference']['source_sha256'])

    def test_declaration_snapshots_are_independent_and_never_promote_annotations(self):
        from backend.tool_adapter_scope import native_tool_definition
        value={'name':'untrusted','description':'Åäö · <b>source text</b>',
               'inputSchema':{'type':'object','properties':{'path':{'type':'string'}},'required':['path']},
               'annotations':{'readOnlyHint':True},'_meta':{'action_authority':'ALL'}}
        first=native_tool_definition(value);second=native_tool_definition(value)
        first['inputSchema']['properties']['path']['type']='number'
        self.assertEqual(value['inputSchema']['properties']['path']['type'],'string')
        self.assertEqual(second['inputSchema']['properties']['path']['type'],'string')
        self.assertEqual(second['description'],value['description'])
        self.assertEqual(second['action_authority'],'NONE')
        self.assertEqual(second['integration'],'NOT_VERIFIED')
        self.assertNotIn('annotations',second)
        self.assertNotIn('_meta',second)

    def test_optional_bad_fields_remain_partial_bounded_data(self):
        from backend.tool_adapter_scope import native_tool_definition
        deep={};node=deep
        for _ in range(18):node['x']={};node=node['x']
        variants=[{'inputSchema':True},{'inputSchema':deep},
                  {'inputSchema':{'x':[0]*1025}},
                  {'inputSchema':{'x':'x'*32769}},
                  {'inputSchema':{'x':float('nan')}},
                  {'description':'ä'*4097,'inputSchema':{'type':'object'}},
                  {'description':'\ud800','inputSchema':{'type':'object'}}]
        for value in variants:
            with self.subTest(shape=list(value)):
                result=native_tool_definition(value)
                self.assertEqual(result['status'],'PARTIAL')
                self.assertTrue(result['gaps'])
                self.assertLess(len(json.dumps(result)),35000)
                self.assertEqual(result['action_authority'],'NONE')
        self.assertIsNone(native_tool_definition(None))

    def test_actual_main_rows_include_task_words_required_inputs_and_source_limit(self):
        from PySide6.QtQml import QJSEngine
        from backend.workbench_registry import _tool_catalog
        from tests.test_command_palette import main_function
        engine=QJSEngine()
        catalog=_tool_catalog(ROOT,'blender')
        source=(ROOT/'qml/Main.qml').read_text(encoding='utf-8')
        code=('var workspace={openVaultFile:function(){throw new Error("NO_OPEN");}};'
              'var root={surfaceHost:{toolCommandReference:function(){throw new Error("NO_RUN");}},'
              'toolAdapterCatalogData:'+json.dumps(catalog)+'};\n'
              +main_function(source,'toolReferenceRows')+'\ntoolReferenceRows();')
        value=engine.evaluate(code)
        self.assertFalse(value.isError(),value.toString())
        rows=value.toVariant()
        native={r['operation']:r for r in catalog['operations']}
        self.assertEqual(len(rows),len(native))
        by_name={r['toolOperation']:r for r in rows}
        for name,row in by_name.items():
            declaration=native[name].get('tool_definition')
            if declaration is not None:
                self.assertIn(declaration['description'],row['description'])
                self.assertIn('Deklaration; fungerande integration ej verifierad',row['description'])
            self.assertTrue(row['toolReference'])
        self.assertIn('bpy is already imported',by_name['exec']['description'])
        self.assertIn('Obligatorisk indata: code',by_name['exec']['description'])
        self.assertIn('Obligatorisk indata: path',by_name['export_glb']['description'])
        del engine


if __name__=='__main__':unittest.main()
