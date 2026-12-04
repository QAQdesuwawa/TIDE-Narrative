"""Source trace coverage is observable; semantic completeness is not inferred."""


def receipt(archive,result):
    supplied=archive.get('source_scope_receipt',{}).get('source_ids')
    if supplied is None:supplied=[u['id'] for u in archive.get('units',[])]
    supplied=list(dict.fromkeys(supplied));allowed=set(supplied)
    cited={r['source'] for n in result.get('nodes',[]) for r in n.get('evidence',[])} & allowed
    scenes=[]
    for scene in archive.get('scenes',[]):
        ids=[s for s in scene.get('units',[]) if s in allowed]
        if not ids:continue
        refs=[s for s in ids if s in cited]
        scenes.append(dict(scene=scene['id'],source_ids=ids,cited_source_ids=refs,
            state='has_output_evidence' if refs else 'no_output_evidence'))
    untouched=[s['scene'] for s in scenes if not s['cited_source_ids']]
    return dict(method='exact_source_membership_not_semantic_judgment',
        model_complete_marker=bool(result.get('completed')),
        source_count=len(supplied),cited_source_count=len(cited),
        uncited_source_ids=[s for s in supplied if s not in cited],scenes=scenes,
        unreferenced_scenes=untouched,review_required=bool(untouched),
        semantic_coverage_verified=False,
        meaning='uncited_is_not_proven_omitted; cited_is_not_proven_fully_understood; no_memory_rewrite')
