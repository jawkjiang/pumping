"""
网架数据生成器

从Excel中加载节点、线路等网架信息。
"""

import pandas as pd
from pathlib import Path
from typing import Optional, Dict, List


class NetworkGenerator:
    """网架数据生成器"""
    
    def __init__(self, config):
        """
        初始化网架生成器
        
        Args:
            config: 数据生成配置
        """
        self.config = config
        
        # 网架数据
        self.bus_data: Optional[pd.DataFrame] = None
        self.line_data: Optional[pd.DataFrame] = None
        
        # Excel文件路径（假设位置）
        self.excel_path = self._find_network_excel()
    
    
    def _find_network_excel(self) -> Optional[Path]:
        """
        寻找网架数据Excel文件
        
        Returns:
            Excel文件路径，如果找不到返回None
        """
        
        # 可能的Excel位置
        possible_paths = [
            Path(self.config.DATA_DIR) / "network.xlsx",
            Path(self.config.DATA_DIR) / "grid.xlsx",
            Path(self.config.DATA_DIR) / "Hunan_network.xlsx",
            Path(self.config.DATA_DIR) / "src" / "network.xlsx",
        ]
        
        for path in possible_paths:
            if path.exists():
                print(f"✓ 找到网架数据: {path}")
                return path
        
        print("⚠️  未找到网架Excel文件")
        return None
    
    
    def load_excel_data(self) -> bool:
        """
        加载Excel中的网架数据
        
        Returns:
            是否成功加载
        """
        
        if self.excel_path is None:
            print("⚠️  无法加载网架数据：Excel文件不存在")
            return False
        
        try:
            # 尝试读取节点表
            try:
                self.bus_data = pd.read_excel(self.excel_path, sheet_name='Bus', engine='openpyxl')
                print(f"✓ 加载节点表: {len(self.bus_data)} 个节点")
            except Exception as e:
                print(f"⚠️  无法读取Bus表: {e}")
                return False
            
            # 尝试读取线路表
            try:
                self.line_data = pd.read_excel(self.excel_path, sheet_name='Line', engine='openpyxl')
                print(f"✓ 加载线路表: {len(self.line_data)} 条线路")
            except Exception as e:
                print(f"⚠️  无法读取Line表: {e}")
                return False
            
            return True
            
        except Exception as e:
            print(f"✗ 加载Excel失败: {e}")
            return False
    
    
    def get_buses(self) -> Optional[pd.DataFrame]:
        """获取节点数据"""
        return self.bus_data
    
    
    def get_lines(self) -> Optional[pd.DataFrame]:
        """获取线路数据"""
        return self.line_data
    
    
    def get_renewable_nodes(self) -> List[int]:
        """
        获取有新能源的节点
        
        Returns:
            节点ID列表
        """
        
        renewable_by_node = self.config.get_renewable_by_node()
        return list(renewable_by_node.keys())
    
    
    def get_thermal_capacity(self) -> Dict[int, float]:
        """
        获取各节点火电装机
        
        Returns:
            {节点ID: 装机MW}
        """
        
        if self.bus_data is None:
            return {}
        
        thermal = {}
        for _, row in self.bus_data.iterrows():
            if row['Gen'] > 0:
                thermal[int(row['Bus'])] = float(row['Gen'])
        
        return thermal
    
    
    def get_hydro_capacity(self) -> Dict[int, float]:
        """
        获取各节点水电装机
        
        Returns:
            {节点ID: 装机MW}
        """
        
        if self.bus_data is None:
            return {}
        
        hydro = {}
        for _, row in self.bus_data.iterrows():
            if row['Hyd'] > 0:
                hydro[int(row['Bus'])] = float(row['Hyd'])
        
        return hydro


class NetworkValidator:
    """网架验证器"""
    
    def __init__(self, network_gen: NetworkGenerator):
        """
        初始化验证器
        
        Args:
            network_gen: 网架生成器
        """
        self.network_gen = network_gen
    
    
    def validate_network(self) -> Dict:
        """
        验证网架数据完整性
        
        Returns:
            验证报告
        """
        
        report = {
            'valid': True,
            'errors': [],
            'warnings': []
        }
        
        # 检查节点表
        if self.network_gen.bus_data is None:
            report['valid'] = False
            report['errors'].append("节点表未加载")
        else:
            num_buses = len(self.network_gen.bus_data)
            required_columns = {'Bus', 'Name', 'Gen', 'Hyd'}
            actual_columns = set(self.network_gen.bus_data.columns)
            
            if not required_columns.issubset(actual_columns):
                missing = required_columns - actual_columns
                report['errors'].append(f"节点表缺少列: {missing}")
                report['valid'] = False
            else:
                report['bus_count'] = num_buses
        
        # 检查线路表
        if self.network_gen.line_data is None:
            report['valid'] = False
            report['errors'].append("线路表未加载")
        else:
            num_lines = len(self.network_gen.line_data)
            required_columns = {'From', 'To', 'X', 'LIMIT'}
            actual_columns = set(self.network_gen.line_data.columns)
            
            if not required_columns.issubset(actual_columns):
                missing = required_columns - actual_columns
                report['errors'].append(f"线路表缺少列: {missing}")
                report['valid'] = False
            else:
                report['line_count'] = num_lines
        
        # 检查新能源节点
        renewable_nodes = self.network_gen.get_renewable_nodes()
        report['renewable_nodes'] = len(renewable_nodes)
        
        # 检查火电节点
        thermal = self.network_gen.get_thermal_capacity()
        report['thermal_nodes'] = len(thermal)
        report['total_thermal_mw'] = sum(thermal.values())
        
        # 检查水电节点
        hydro = self.network_gen.get_hydro_capacity()
        report['hydro_nodes'] = len(hydro)
        report['total_hydro_mw'] = sum(hydro.values())
        
        return report
