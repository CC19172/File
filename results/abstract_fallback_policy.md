# 摘要替代审核补充规则

用户在第四批（第26—45篇）明确要求：PDF错配或只有补充材料时，改用已确定属于目标文献的原始摘要审核。

- 先核对PDF身份，并保留pdf_title_check与pdf_content_status。
- 原始摘要须与清单的文献ID、题名和DOI对应；不以错配PDF或补充材料代替主文证据。
- 根据摘要可证实的I1–I4及D/L标准给出摘要层面decision。证据不足为UNCERTAIN。
- 摘要判断使用decision_stage=ABSTRACT_SCREENING及evidence_basis=ABSTRACT_MISMATCH或ABSTRACT_SUPPLEMENT；证据source_id=ABSTRACT，不编造主文页码。全文决定fulltext_decision=UNCERTAIN，并保留全文待核查代码。
- 累计进度中的纳排数字含摘要层面决定，不能视为已完成全部全文审核。
- 本规则已正式并入screening_rules.txt，并与review_instructions.txt及README.md同步。仅改变错配及补充材料的证据处理方式，不改变主题资格标准。前25篇历史待核查记录按新规则复审，另存修订记录；未受影响的历史决定不变。
## 与PDF多模态审核的衔接

正确目标PDF的文本提取异常不等于主文缺失。应先尝试页面渲染与目视核读；证据充分时按全文审核，使用PDF_VISUAL或PDF_MIXED。只有文本与目视核读均不能提供充分证据时，才使用目标摘要，标记ABSTRACT_UNREADABLE_PDF并保留相应全文待核查代码。错配、仅补充材料或缺失仍执行原摘要替代规则。以screening_rules.txt中的PDF多模态审核补充规则为准。

