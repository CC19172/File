# 摘要替代审核补充规则

用户在第四批（第26—45篇）明确要求：PDF错配或只有补充材料时，改用已确定属于目标文献的原始摘要审核。

- 先核对PDF身份，并保留pdf_title_check与pdf_content_status。
- 原始摘要须与清单的文献ID、题名和DOI对应；不以错配PDF或补充材料代替主文证据。
- 根据摘要可证实的I1–I4及D/L标准给出摘要层面decision。证据不足为UNCERTAIN。
- 摘要判断使用decision_stage=ABSTRACT_SCREENING及evidence_basis=ABSTRACT_MISMATCH或ABSTRACT_SUPPLEMENT；证据source_id=ABSTRACT，不编造主文页码。全文决定fulltext_decision=UNCERTAIN，并保留全文待核查代码。
- 累计进度中的纳排数字含摘要层面决定，不能视为已完成全部全文审核。
- 原screening_rules.txt保持不变。本补充规则仅改变错配及补充材料的证据处理方式，不改变主题资格标准。第1–25篇的既往结论未在第四批重新裁决。
