from sqlglot import exp

def is_table_volatile(tree):
    if not isinstance(tree, exp.Create):
        return False
    else:
        table_prop = tree.find(exp.StabilityProperty)
        if table_prop is None:
            return False
        if table_prop.name.upper() == "VOLATILE":
            return True
        else:
            return False

def full_name(table):
    if table.db:
        return f"{table.db}.{table.name}"
    else:
        return table.name

def get_table_lineage (tree,temp_tables):
    WRITE_TYPES=(
        exp.Create,
        exp.Insert,
        exp.Update,
        exp.Merge 
    )
    if not isinstance(tree, WRITE_TYPES):
        return None #plain SELECT , no lineage

    first_level = tree.this
    if isinstance(first_level, exp.Table):
        target_table_node = first_level
    elif isinstance(first_level,exp.Schema) and isinstance(first_level.this, exp.Table):
         target_table_node = first_level.this
    else:       
        print("WARNING: target could not be determined")
        return None


    sources = []
    for node in tree.find_all(exp.Table):
        if node is not target_table_node:
            temp_src_list = temp_tables.get(full_name(node))
            if temp_src_list is not None:
                sources.extend(temp_src_list)               
            else:
                sources.append(full_name(node))
    
    if is_table_volatile(tree):        
        temp_tables[full_name(target_table_node)] =sources
        print(f"INFO: target table {full_name(target_table_node)} is volatile/temp table log. Special handling;add target as dictionary ")
        return None  

    return (full_name(target_table_node), sources)

